// SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
// The chip on the emulated cartridge: registers, memory map, memory slots, job files.
// Contract: docs/SPEC_REGS.md, docs/SPEC_GP.md section 8.
#pragma once
#include "pch.h"
#include "SNES/Coprocessors/BaseCoprocessor.h"
#include "SNES/Coprocessors/Sfx/SfxCore.h"

class SnesConsole;
class SnesMemoryManager;
class MemoryMappings;
class Emulator;

class SfxChip final : public BaseCoprocessor
{
private:
	struct BusWrite { uint32_t Clock, Addr, Value; };

	SnesConsole* _console;
	SnesMemoryManager* _memoryManager;
	Emulator* _emu;
	uint8_t* _rom;
	uint32_t _romSize; // padded to 4 KB with zeros; the image's own size is next
	uint32_t _imageSize;
	uint8_t* _ram;
	bool _battery;
	unique_ptr<SfxCore> _core;
	vector<unique_ptr<IMemoryHandler>> _romPages, _ramPages;

	uint8_t _mul[4] = {};
	uint8_t _probe = 0;

	// a job on the console's clock
	uint64_t _goClock = 0; // master clock of GO
	int64_t _second = -1;  // the pending second slot of a bus cycle...
	int _secondFor = 0;    // ...and the memories it is for
	int64_t _regularRom = 0, _regularRam = 0; // the next slots of a regular pattern
	int64_t _seen = 0;     // the clock up to which the chip has run
	uint32_t _goFrame = 0;
	uint16_t _goLine = 0;

	// switches, read from the environment at every GO
	int _pattern = 0;       // an index of SfxPatternNames; 0: the console's bus
	int _slotsPerCycle = 0; // of the bus: 0 as measured, 1 or 2 for both memories
	bool _dmaSlots = true, _idleSlots = true;

	uint32_t _jobs = 0;
	// ABORT_WAIT (SPEC_GP sections 5 and 7)
	bool _waiting = false;      // it runs
	bool _errorSeen = false;    // the 65816 has read the last job's error since it ended
	uint32_t _lastJob = 0;      // the number of that job
	string _waitFor;            // what started the wait
	uint32_t _waitJob = 0;
	uint64_t _waitFrom = 0;     // master clock
	uint64_t _cycle = 0;        // master clock at the start of the present bus cycle
	uint32_t _earlyGo = 0;      // GOs written too early
	bool _neverEnds = false;    // SFX_TEST_NEVER_ENDS: the present job stays BUSY until ABORT or RESET
	uint32_t _earlyWrites = 0;  // bytes the 65816 wrote to cart RAM too early

	uint32_t _busyWrites = 0; // bytes the 65816 wrote to cart RAM during the job
	bool _dumping = false;
	vector<uint8_t> _dump;
	vector<BusWrite> _writes;

	int64_t Clock();
	void ReadSwitches();
	void Go();
	void Slot(uint32_t addr, uint8_t length, bool dma, bool idle);
	void JobEnded();
	void LogLine(bool job);
	void StartWait(string why, uint32_t job, int64_t clock);
	void EndWait();
	void Watch();
	void ReportEarly(const char* what);
	void StartDump();
	void EndDump();

public:
	SfxChip(SnesConsole* console, uint8_t* rom, uint32_t romSize, uint32_t imageSize, uint8_t* ram, bool battery);
	~SfxChip();

	void MapHandlers(MemoryMappings& mm);

	// The start of an S-CPU bus cycle of so many master clocks. addr: its A-bus address
	__forceinline void OnBusCycle(uint32_t addr, uint8_t length, bool dma, bool idle)
	{
		if(_waiting) {
			Watch();
		}
		if(_core->Busy() || _core->Pending()) {
			Slot(addr, length, dma, idle);
		}
	}

	// Brings the chip up to the console's present
	void Sync();
	void OnRamWrite(uint32_t offset, uint8_t value);

	void Reset() override;
	void LoadBattery() override;
	void SaveBattery() override;
	uint8_t Read(uint32_t addr) override;
	uint8_t Peek(uint32_t addr) override;
	void PeekBlock(uint32_t addr, uint8_t* output) override;
	void Write(uint32_t addr, uint8_t value) override;
	AddressInfo GetAbsoluteAddress(uint32_t address) override;
	void Serialize(Serializer& s) override;
};
