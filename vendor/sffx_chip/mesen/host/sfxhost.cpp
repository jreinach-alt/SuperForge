// SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
// The C++ model alone, with the reference's slot patterns or a list of slots, for tests without an emulator.
#include "../src/SfxCore.h"
#include <vector>

struct Host
{
	std::vector<uint8_t> Rom, Ram;
	SfxCore Core;
	struct Write { int64_t Clock; uint32_t Offset; uint8_t Value; };
	std::vector<Write> Writes;
	std::vector<int64_t> Slots[2];
	int BusyWrites = 0;
	int64_t End = 0; // the last job's end, on its clock
};

extern "C" {
Host* sfx_new(const uint8_t* rom, uint32_t size)
{
	Host* h = new Host();
	h->Rom.assign(rom, rom + size);
	h->Ram.assign(SfxRamSize, 0);
	h->Core.Init(h->Rom.data(), size, h->Ram.data());
	return h;
}

void sfx_free(Host* h) { delete h; }
int32_t* sfx_data(Host* h) { return h->Core.S.Data; }

void sfx_program(Host* h, const uint64_t* words)
{
	memcpy(h->Core.S.Prog, words, sizeof(h->Core.S.Prog));
	h->Core.DecodeProgram();
}

int32_t* sfx_act(Host* h) { return h->Core.S.Act; }
uint8_t* sfx_cmap(Host* h) { return h->Core.S.Cmap; }
uint8_t* sfx_ram(Host* h) { return h->Ram.data(); }
const SfxState* sfx_state(Host* h) { return &h->Core.S; }

// What the 65816 writes to cart RAM during the next job: clocks ascending, offsets, bytes
void sfx_writes(Host* h, const int64_t* clocks, const uint32_t* offsets, const uint8_t* bytes, int count)
{
	h->Writes.clear();
	for(int i = 0; i < count; i++) {
		h->Writes.push_back({ clocks[i], offsets[i], bytes[i] });
	}
}

// Slots at listed clocks, ascending, instead of a pattern
void sfx_slots(Host* h, const int64_t* rom, int romCount, const int64_t* ram, int ramCount)
{
	h->Slots[0].assign(rom, rom + romCount);
	h->Slots[1].assign(ram, ram + ramCount);
}

// Runs one job to its end; its clocks, or -1 when it did not end in time. pattern: an index
// of SfxPatternNames, 0 for the slots of sfx_slots; go: the clock of a display frame at GO
int64_t sfx_run(Host* h, uint32_t list, int pattern, int64_t go, int64_t maxClocks)
{
	SfxCore& core = h->Core;
	size_t at[2] = { 0, 0 }, write = 0;
	int64_t next[2];
	auto advance = [&](int m, int64_t from) {
		if(pattern) {
			next[m] = SfxNextRegularSlot(pattern, m ? SfxRam : SfxRom, go + from) - go;
		} else {
			next[m] = at[m] < h->Slots[m].size() ? h->Slots[m][at[m]++] : INT64_MAX;
		}
	};
	advance(0, 0);
	advance(1, 0);
	h->BusyWrites = 0;
	auto writes = [&](int64_t until) {
		for(; write < h->Writes.size() && h->Writes[write].Clock <= until; write++) {
			auto& w = h->Writes[write];
			core.Run(w.Clock);
			h->BusyWrites += core.Busy();
			h->Ram[w.Offset & (SfxRamSize - 1)] = w.Value;
		}
	};
	core.S.List = list;
	core.Go(h->End);
	while(core.Busy()) {
		int64_t t = next[0] < next[1] ? next[0] : next[1];
		if(t > maxClocks) {
			writes(maxClocks);
			core.Run(maxClocks);
			if(core.Busy()) { // ABORT at that clock
				core.Abort(maxClocks);
				core.StartWait(maxClocks);
				h->End = maxClocks;
				return -1;
			}
			break;
		}
		writes(t);
		core.Run(t);
		if(!core.Busy()) {
			break; // what outlives the job waits for the next slot
		}
		int memories = (next[0] == t ? SfxRom : 0) | (next[1] == t ? SfxRam : 0);
		core.Grant(t, memories);
		for(int m = 0; m < 2; m++) {
			if(next[m] == t) {
				advance(m, t + 1);
			}
		}
	}
	writes(INT64_MAX);
	h->Writes.clear();
	h->End = core.S.Clocks;
	return core.S.Clocks;
}

// The cart RAM write that has outlived the last job: offset << 8 | byte, or -1
int64_t sfx_late(Host* h)
{
	const SfxPort& p = h->Core.S.Port[1];
	return p.Late && p.Write ? (int64_t)p.Addr << 8 | p.Value : -1;
}

// Slots of both memories between jobs
void sfx_idle(Host* h, int slots)
{
	for(int i = 0; i < slots; i++) {
		h->End += 32;
		h->Core.Grant(h->End, SfxRom | SfxRam);
	}
}

// Is a 65816 write to cart RAM that begins so many clocks after the last job's end too early?
int sfx_early(Host* h, int64_t clocks) { return h->Core.TooEarly(h->End + clocks); }

// The 65816 reads STATUS so many clocks after the last job's end
void sfx_read_status(Host* h, int64_t clocks)
{
	if(h->Core.Unread()) {
		h->Core.StartWait(h->End + clocks);
	}
}

void sfx_reset(Host* h)
{
	h->Core.Reset(h->End);
	h->Core.StartWait(h->End);
}

// status, error, submitted, kept, dropped, peak, ROM grants, RAM grants, broken rules, busy writes
void sfx_result(Host* h, int32_t* out)
{
	const SfxState& s = h->Core.S;
	int32_t v[10] = { h->Core.Status(), s.Error, s.Submitted, s.Kept, s.Dropped, s.Peak,
		(int32_t)s.RomUsed, (int32_t)s.RamUsed, (int32_t)s.Broken, h->BusyWrites };
	for(int i = 0; i < 10; i++) {
		out[i] = v[i];
	}
}
}
