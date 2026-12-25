// SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
#include "pch.h"
#include <cstdio>
#include <cstdlib>
#include "SNES/Coprocessors/Sfx/SfxChip.h"
#include "SNES/Coprocessors/Sfx/SfxSha256.h"
#include "SNES/SnesConsole.h"
#include "SNES/SnesMemoryManager.h"
#include "SNES/SnesPpu.h"
#include "SNES/MemoryMappings.h"
#include "SNES/RomHandler.h"
#include "Shared/BatteryManager.h"
#include "Shared/Emulator.h"
#include "Shared/MessageManager.h"
#include "Utilities/Serializer.h"

static constexpr uint32_t MappedRam = 0x20000; // what banks $70-$71 and a save file hold
static constexpr uint8_t Id[8] = { 'S', 'F', 'X', 1, 0, 1, 0, 0 }; // $70F0: name, interface version, (PROBE), build

namespace
{
	class SfxRamPage final : public RamHandler
	{
	private:
		SfxChip* _chip;

	public:
		SfxRamPage(SfxChip* chip, uint8_t* ram, uint32_t offset)
			: RamHandler(ram, offset, MappedRam, MemoryType::SnesSaveRam), _chip(chip) {}

		uint8_t Read(uint32_t addr) override
		{
			_chip->Sync();
			return RamHandler::Read(addr);
		}

		void Write(uint32_t addr, uint8_t value) override
		{
			_chip->Sync();
			RamHandler::Write(addr, value);
			_chip->OnRamWrite(GetOffset() + (addr & 0xFFF), value);
		}
	};

	const char* Env(const char* name)
	{
		const char* v = std::getenv(name);
		return v && *v ? v : nullptr;
	}

	void Append(vector<uint8_t>& out, const void* data, size_t size)
	{
		const uint8_t* p = (const uint8_t*)data;
		out.insert(out.end(), p, p + size);
	}
}

SfxChip::SfxChip(SnesConsole* console, uint8_t* rom, uint32_t romSize, uint32_t imageSize, uint8_t* ram, bool battery)
{
	_console = console;
	_memoryManager = console->GetMemoryManager();
	_emu = console->GetEmulator();
	_rom = rom;
	_romSize = romSize;
	_imageSize = imageSize;
	_ram = ram;
	_battery = battery;
	_core.reset(new SfxCore());
	_core->Init(rom, imageSize, ram);
}

SfxChip::~SfxChip()
{
	EndWait(); // a count that is still open gets its line
}

void SfxChip::MapHandlers(MemoryMappings& mm)
{
	for(uint32_t i = 0; i < _romSize; i += 0x1000) {
		_romPages.push_back(unique_ptr<IMemoryHandler>(new RomHandler(_rom, i, _romSize, MemoryType::SnesPrgRom)));
	}
	for(uint32_t i = 0; i < MappedRam; i += 0x1000) {
		_ramPages.push_back(unique_ptr<IMemoryHandler>(new SfxRamPage(this, _ram, i)));
	}

	// The cart's address mask: the image repeats at the next power of two; the rest is open
	uint32_t pages = 1;
	while(pages < _romPages.size()) {
		pages <<= 1;
	}
	auto rom = [&](uint32_t bank, uint32_t addr, uint32_t offset) {
		uint32_t page = (offset >> 12) & (pages - 1);
		if(page < _romPages.size()) {
			mm.RegisterHandler(bank, bank, addr, addr | 0xFFF, _romPages[page].get());
		}
	};
	for(uint32_t bank = 0; bank < 0x100; bank++) {
		uint32_t b = bank & 0x3F;
		if((bank & 0x40) == 0) {
			mm.RegisterHandler(bank, bank, 0x7000, 0x7FFF, this);
			for(uint32_t a = 0x8000; a < 0x10000; a += 0x1000) {
				rom(bank, a, b * 0x8000 + (a & 0x7FFF));
			}
		} else if(bank < 0x70 || bank >= 0xC0) {
			for(uint32_t a = 0; a < 0x10000; a += 0x1000) {
				rom(bank, a, b * 0x10000 + a);
			}
		}
	}
	mm.RegisterHandler(0x70, 0x71, 0x0000, 0xFFFF, _ramPages);
	_memoryManager->Sfx = this;
}

// ---- time ------------------------------------------------------------------------

int64_t SfxChip::Clock()
{
	return (int64_t)(_memoryManager->GetMasterClock() - _goClock) * 4;
}

void SfxChip::ReadSwitches()
{
	auto is = [](const char* name, const char* value) {
		const char* v = Env(name);
		return v && strcmp(v, value) == 0;
	};
	const char* name = Env("SFX_SLOTS");
	name = !name ? "bus" : strcmp(name, "regular") == 0 ? "console" : name;
	_pattern = 0;
	while(_pattern < SfxPatterns && strcmp(name, SfxPatternNames[_pattern]) != 0) {
		_pattern++;
	}
	if(_pattern == SfxPatterns) {
		MessageManager::Log("[SFX] no slot pattern '" + string(name) + "': the console's bus is used");
		_pattern = 0;
	}
	_slotsPerCycle = is("SFX_SLOTS_PER_CYCLE", "1") ? 1 : is("SFX_SLOTS_PER_CYCLE", "2") ? 2 : 0;
	_dmaSlots = !is("SFX_SLOTS_DMA", "0");
	_idleSlots = !is("SFX_SLOTS_IDLE", "0");
}

// The console's bus, as measured in a simulation of the cartridge's own logic: every
// cycle gives each memory a slot at its start, and a second one to a memory it does not address
void SfxChip::Slot(uint32_t addr, uint8_t length, bool dma, bool idle)
{
	_cycle = _memoryManager->GetMasterClock();
	Sync();
	if(_pattern || !(_core->Busy() || _core->Pending()) || (dma && !_dmaSlots) || (idle && !_idleSlots)) {
		return;
	}
	int64_t t = Clock();
	bool busy = _core->Busy();
	if(busy && _neverEnds) {
		return;
	}
	_core->Grant(t, SfxRom | SfxRam);
	if(_slotsPerCycle != 1) {
		uint8_t bank = addr >> 16;
		bool ram = !idle && (bank == 0x70 || bank == 0x71);
		// between accesses the bus holds an address nobody here knows: ROM is the usual one
		bool rom = idle || bank >= 0xC0 || ((bank & 0x40) ? bank < 0x70 : (addr & 0x8000) != 0);
		_second = t + (length == 6 ? 12 : 16);
		_secondFor = _slotsPerCycle == 2 ? SfxRom | SfxRam : (rom ? 0 : SfxRom) | (ram ? 0 : SfxRam);
	}
	if(busy && !_core->Busy()) {
		JobEnded();
	}
}

void SfxChip::Sync()
{
	bool busy = _core->Busy();
	if(!busy && !_core->Pending()) {
		return;
	}
	int64_t t = _seen = Clock();
	if(busy && _neverEnds) {
		return;
	}
	if(_pattern) {
		while(true) {
			int64_t next = std::min(_regularRom, _regularRam);
			if(next > t) {
				break;
			}
			int memories = (_regularRom == next ? SfxRom : 0) | (_regularRam == next ? SfxRam : 0);
			_core->Grant(next, memories);
			if(memories & SfxRom) {
				_regularRom = SfxNextRegularSlot(_pattern, SfxRom, next + 1);
			}
			if(memories & SfxRam) {
				_regularRam = SfxNextRegularSlot(_pattern, SfxRam, next + 1);
			}
		}
	} else if(_second >= 0 && _second <= t) {
		_core->Grant(_second, _secondFor);
		_second = -1;
	}
	_core->Run(t);
	if(busy && !_core->Busy()) {
		JobEnded();
	}
}

void SfxChip::Go()
{
	EndWait(); // the core goes on waiting; what was counted belongs to the job before
	bool waiting = _core->S.Quiet > Clock(), unread = _core->Unread();
	ReadSwitches();
	int64_t now = Clock();
	_goClock = _memoryManager->GetMasterClock();
	_goFrame = _console->GetPpu()->GetFrameCount();
	_goLine = _console->GetPpu()->GetScanline();
	_second = -1;
	_seen = 0;
	_busyWrites = 0;
	_errorSeen = false;
	if(_pattern == SfxNoSlots) {
		_regularRom = _regularRam = INT64_MAX;
	} else if(_pattern) {
		_regularRom = SfxNextRegularSlot(_pattern, SfxRom, 0);
		_regularRam = SfxNextRegularSlot(_pattern, SfxRam, 0);
	}
	_core->Go(now);
	const char* from = Env("SFX_TEST_NEVER_ENDS");
	_neverEnds = from && _jobs >= (uint32_t)atoi(from);
	if(_neverEnds) {
		MessageManager::Log("[SFX] SFX_TEST_NEVER_ENDS: job " + std::to_string(_jobs) + " stays BUSY until ABORT or RESET");
	}
	_waiting = waiting;
	if(unread) {
		_waitFor = "a GO that left an error unread";
		_waitFrom = _goClock;
	}
	StartDump();
}

// ---- files: SFX_LOG=FILE gets a line a job, SFX_DUMP=DIR a file a job ---------------

// A line for a job that ended, or for an ABORT_WAIT in which the 65816 wrote cart RAM or GO
void SfxChip::LogLine(bool job)
{
	const char* path = Env("SFX_LOG");
	FILE* f = path ? fopen(path, "a") : nullptr;
	if(!f) {
		return;
	}
	if(ftell(f) == 0) {
		fprintf(f, "job,frame,line,list,clocks,scene_clocks,status,error,submitted,kept,dropped,peak_active,"
			"rom_grants,ram_grants,instructions,broken,busy_writes,slots,rom_past,early_writes,early_go\n");
	}
	const SfxState& s = _core->S;
	if(job) {
		fprintf(f, "%u,%u,%u,%u,%lld,%lld,%u,%u,%d,%d,%d,%d,%u,%u,%llu,%u,%u,%s,%u,0,0\n", _jobs, _goFrame, _goLine, s.List,
			(long long)s.Clocks, (long long)s.SceneClocks, _core->Status(), s.Error, s.Submitted, s.Kept, s.Dropped,
			s.Peak, s.RomUsed, s.RamUsed, (unsigned long long)s.Instructions, s.Broken, _busyWrites,
			SfxPatternNames[_pattern], s.RomPast);
	} else {
		fprintf(f, "%u,%u,%u,0,0,0,%u,%u,0,0,0,0,0,0,0,0,0,%s,0,%u,%u\n", _waitJob, _goFrame, _goLine, _core->Status(),
			s.Error, SfxPatternNames[_pattern], _earlyWrites, _earlyGo);
	}
	fclose(f);
}

void SfxChip::StartWait(string why, uint32_t job, int64_t clock)
{
	EndWait();
	_waiting = true;
	_waitFor = why;
	_waitJob = job;
	_waitFrom = _goClock + clock / 4;
	_core->StartWait(clock);
}

void SfxChip::EndWait()
{
	_waiting = false;
	if(_earlyWrites || _earlyGo) {
		LogLine(false);
		_earlyWrites = _earlyGo = 0;
	}
}

void SfxChip::ReportEarly(const char* what)
{
	char text[200];
	if(_core->Unread()) {
		snprintf(text, sizeof(text), "[SFX] job %u ended with error %u: the 65816 writes %s before it has read STATUS",
			_waitJob, _core->S.Error, what);
	} else {
		int64_t after = (int64_t)(_cycle - _waitFrom) * 4;
		snprintf(text, sizeof(text), "[SFX] job %u: the 65816 writes %s %lld clocks after %s: %lld are required",
			_waitJob, what, (long long)(after < 0 ? 0 : after), _waitFor.c_str(), (long long)SfxAbortWait);
	}
	MessageManager::Log(text);
}

void SfxChip::Watch()
{
	_cycle = _memoryManager->GetMasterClock();
	if(Clock() >= _core->S.Quiet) {
		EndWait();
	}
}

void SfxChip::JobEnded()
{
	const SfxState& s = _core->S;
	LogLine(true);
	_lastJob = _jobs;
	if(s.Error) { // until STATUS is read; the core has noted it
		EndWait();
		_waiting = true;
		_waitJob = _jobs;
	}
	if(s.Broken) {
		MessageManager::Log("[SFX] job " + std::to_string(_jobs) + " broke a rule of SPEC_GP section 5");
	}
	if(s.RomPast) {
		char where[12];
		snprintf(where, sizeof(where), "%06X", s.RomPast);
		MessageManager::Log("[SFX] job " + std::to_string(_jobs) + " reads ROM past the end of the image, first at $" + where
			+ ": 0 here, anything on the card");
	}
	EndDump();
	_jobs++;
}

void SfxChip::StartDump()
{
	_dumping = false;
	if(!Env("SFX_DUMP")) {
		return;
	}
	if(const char* range = Env("SFX_DUMP_JOBS")) { // FIRST-LAST
		unsigned first = 0, last = 0;
		if(sscanf(range, "%u-%u", &first, &last) != 2 || _jobs < first || _jobs > last) {
			return;
		}
	}
	_dumping = true;
	_writes.clear();
	_dump.clear();
	const SfxState& s = _core->S;
	Append(_dump, s.Prog, sizeof(s.Prog));
	Append(_dump, s.Data, sizeof(s.Data));
	Append(_dump, s.Cmap, sizeof(s.Cmap));
	Append(_dump, _ram, SfxRamSize);
}

void SfxChip::EndDump()
{
	const char* dir = Env("SFX_DUMP");
	if(!_dumping || !dir) {
		return;
	}
	_dumping = false;
	const SfxState& s = _core->S;
	vector<uint8_t> head;
	uint32_t version = 2, count = (uint32_t)_writes.size();
	uint8_t hash[32];
	SfxSha256(_rom, _imageSize, hash);
	Append(head, "SFXJ", 4);
	Append(head, &version, 4);
	Append(head, hash, 32);
	Append(head, &s.List, 4);
	Append(head, &count, 4);
	Append(head, _writes.data(), count * sizeof(BusWrite));
	Append(_dump, _ram, SfxRamSize);
	uint8_t tail[20] = { _core->Status(), s.Error };
	memcpy(tail + 2, s.Perf, 16);
	tail[18] = (uint8_t)_pattern;
	tail[19] = (uint8_t)std::min(_busyWrites, 255u);
	Append(_dump, tail, sizeof(tail));

	char name[32];
	snprintf(name, sizeof(name), "/job_%05u.sfxj", _jobs);
	if(FILE* f = fopen((string(dir) + name).c_str(), "wb")) {
		fwrite(head.data(), 1, head.size(), f);
		fwrite(_dump.data(), 1, _dump.size(), f);
		fclose(f);
	} else {
		MessageManager::Log("[SFX] cannot write into " + string(dir));
	}
}

void SfxChip::OnRamWrite(uint32_t offset, uint8_t value)
{
	if(_core->Busy() && _busyWrites++ == 0) { // SPEC_GP section 5
		char where[8];
		snprintf(where, sizeof(where), "%05X", offset);
		MessageManager::Log("[SFX] job " + std::to_string(_jobs) + ": the 65816 writes cart RAM while the chip is busy, at $" + where);
	}
	// the write begins with its bus cycle: that is what the 65816 had to wait with
	if(_core->TooEarly((int64_t)(_cycle - _goClock) * 4) && _earlyWrites++ == 0) {
		char what[40];
		snprintf(what, sizeof(what), "cart RAM at $%05X", offset);
		ReportEarly(what);
	}
	if(_dumping && _core->Busy()) {
		_writes.push_back({ (uint32_t)Clock(), 0x700000 + offset, value });
	}
}

// ---- registers --------------------------------------------------------------------

uint8_t SfxChip::Read(uint32_t addr)
{
	Sync();
	uint32_t r = addr & 0x3FF;
	if(r == 0x01 && !_core->Busy() && _core->S.Error && !_errorSeen) {
		_errorSeen = true; // the wait counts from here, the end of this read: 4 master clocks on
		StartWait("it read error " + std::to_string(_core->S.Error), _lastJob, Clock() + 16);
	}
	return Peek(addr);
}

uint8_t SfxChip::Peek(uint32_t addr)
{
	const SfxState& s = _core->S;
	uint32_t r = addr & 0x3FF;
	if(r >= 0x20 && r < 0x30) {
		return s.Perf[r - 0x20];
	}
	if(r >= 0x04 && r < 0x08) {
		return (uint8_t)(s.List >> 8 * (r & 3));
	}
	if(r >= 0x14 && r < 0x18) {
		int32_t a = (int16_t)(_mul[0] | _mul[1] << 8), b = (int16_t)(_mul[2] | _mul[3] << 8);
		return (uint8_t)((uint32_t)(a * b) >> 8 * (r & 3));
	}
	if(r == 0xF4) {
		return (uint8_t)~_probe;
	}
	if(r >= 0xF0 && r < 0xF8) {
		return Id[r - 0xF0];
	}
	return r == 0x01 ? _core->Status() : r == 0x02 ? s.Error : 0;
}

void SfxChip::PeekBlock(uint32_t addr, uint8_t* output)
{
	for(uint32_t i = 0; i < 0x1000; i++) {
		output[i] = Peek(i);
	}
}

void SfxChip::Write(uint32_t addr, uint8_t value)
{
	Sync();
	SfxState& s = _core->S;
	uint32_t r = addr & 0x3FF;
	if(_dumping && _core->Busy()) {
		_writes.push_back({ (uint32_t)Clock(), 0x7000 + r, value });
	}
	if(r == 0x00) {
		if(value & 0x80) {
			_core->Reset(Clock());
		} else if(value & 0x02) {
			_core->Abort(Clock());
		}
		if(value & 0x82) {
			_lastJob = _jobs;
			if(value & 0x80 || !_core->Unread()) { // ABORT keeps an error, and the duty to read it
				StartWait(value & 0x80 ? "RESET" : "ABORT", _jobs, Clock());
			}
		}
		if((value & 0x01) && !_core->Busy()) { // GO while busy is ignored
			// the job runs as always. The rule counts from the first read of an error, not before it
			if(!_core->Unread() && _core->TooEarly((int64_t)(_cycle - _goClock) * 4)) {
				_earlyGo++;
				ReportEarly("GO");
			}
			Go();
		}
	} else if(r == 0x01) {
		s.Done &= ~(value >> 1 & 3);
	} else if(r >= 0x04 && r < 0x08) {
		int shift = 8 * (r & 3);
		s.List = (s.List & ~(0xFFu << shift)) | (uint32_t)value << shift;
	} else if(r >= 0x10 && r < 0x14) {
		_mul[r & 3] = value;
	} else if(r == 0xF4) {
		_probe = value;
	}
}

AddressInfo SfxChip::GetAbsoluteAddress(uint32_t address)
{
	return { -1, MemoryType::None };
}

// ---- the rest -----------------------------------------------------------------------

void SfxChip::Reset()
{
	// the console's reset: the loaded program stays. The master clock has already gone back
	// to 0, so the job stops where it was last seen and what is still out is served now
	_core->Reset(_seen);
	_core->Settle();
	EndWait();
	_core->S.Quiet = 0;
	_errorSeen = false;
	_cycle = 0;
	_goClock = 0;
	_dumping = false;
	_probe = 0;
	memset(_mul, 0, sizeof(_mul));
}

void SfxChip::LoadBattery()
{
	if(_battery) {
		_emu->GetBatteryManager()->LoadBattery(".srm", _ram, MappedRam);
	}
}

void SfxChip::SaveBattery()
{
	if(_battery) {
		_emu->GetBatteryManager()->SaveBattery(".srm", _ram, MappedRam);
	}
}

void SfxChip::Serialize(Serializer& s)
{
	uint32_t layout = SfxContract << 24 | (uint32_t)sizeof(SfxState), expected = layout;
	SV(layout);
	uint8_t* state = (uint8_t*)&_core->S;
	SVArray(state, (uint32_t)sizeof(SfxState));
	SVArray(_mul, 4);
	SV(_probe); SV(_goClock); SV(_second); SV(_secondFor); SV(_regularRom); SV(_regularRam); SV(_pattern); SV(_dmaSlots); SV(_idleSlots);
	SV(_slotsPerCycle); SV(_busyWrites); SV(_errorSeen); SV(_neverEnds); SV(_lastJob); SV(_waitJob); SV(_waitFrom); SV(_goFrame); SV(_goLine);
	if(!s.IsSaving()) {
		if(layout != expected) { // saved by a core of another contract
			_core->Init(_rom, _imageSize, _ram);
			MessageManager::Log("[SFX] the saved state is another revision's: the chip was reset");
		}
		_core->DecodeProgram();
		_dumping = false;
		_waiting = _core->S.Quiet > 0;
		_earlyWrites = _earlyGo = 0;
	}
}
