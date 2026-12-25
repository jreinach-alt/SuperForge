// SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
// The chip as a program: a port of ref/gp.py and ref/chip.py (contract: docs/SPEC_*.md).
// It knows nothing of the emulator, so it also builds alone (mesen/host).
//
// Results are the reference's bit for bit. Time is event driven: a memory access waits for
// Grant(), so cart RAM changes while the console runs. A line's pixels are computed when
// the program ends the line (their inputs are frozen by the rules of SPEC_GP section 5);
// what is replayed against the grants is their clock and their bytes.
#pragma once
#include <cstdint>
#include <cstring>

constexpr int SfxProgWords = 1024;
constexpr int SfxDataWords = 512;
constexpr uint32_t SfxRamSize = 0x80000;
constexpr int SfxVertices = 768;
constexpr int64_t SfxPatience = 1 << 21; // an access not over this long after its request: error 6
constexpr int64_t SfxAbortWait = 256;    // ABORT_WAIT: no 65816 write to cart RAM so soon after ABORT, RESET or a job with an error
constexpr uint32_t SfxContract = 2;      // the revision of docs/SPEC_*.md this follows

extern const uint64_t SfxDefaultProgram[SfxProgWords];

struct SfxInstr
{
	uint8_t Op, M;
	uint16_t D, A, B, Target;
	int16_t Simm;
};

enum class SfxWait : uint8_t { None, Halted, Rom, Ram, Line, Sync };

// The clock of one pixel or run of the resolve stage (SPEC_PIXEL section 8)
// PixUnder: the cutout pixel that follows hangs on the texel that is being fetched
enum SfxPixOp : uint8_t { PixRun, PixPlain, PixHit, PixFetch, PixFail, PixClear, PixUnder };

struct SfxLine
{
	static constexpr int MaxOps = 10272; // 504 pixels and runs + 32 cutout spans of 258 + 1
	uint8_t Ops[MaxOps];
	uint32_t Addr[512];
	uint8_t Data[512];
	int32_t OpCount, OpPos, Bytes, BytePos, Width;
	int32_t Held;                // the texel word cache before the line
	int64_t Ended;               // when the program and the span engine are done with it
	int64_t Resolved, Stored;    // when it left each stage
	int64_t AddrFree, FetchFree; // the two steps of the resolve stage
	int64_t Known;               // when a depth test under a texel being fetched is made; 0: no such
	bool Under;                  // ...starts with the next pixel
	bool Resolving, Storing;
	bool Asked;                  // a fetch waits for its grant since AddrFree
};

// One memory's port. The cartridge logic around the chip cannot be told to drop a request: one that was made when its
// job was cut short is served by a later slot (SPEC_GP section 7)
struct SfxPort
{
	int64_t Free;     // when the last access is over; the next request goes out then at the earliest
	bool TooLate;     // the present request got a slot that ends after its deadline
	bool Late;        // a request that outlived its job waits for a slot
	int64_t Request;  // when that one was made
	bool Write;
	uint32_t Addr;
	uint8_t Value;
};

// Everything a saved state needs; plain data.
struct SfxState
{
	uint64_t Prog[SfxProgWords];
	int32_t Data[SfxDataWords];
	int32_t Act[2048];
	int32_t Vtx[SfxVertices][3];
	int32_t Tri[512];
	int32_t Lnk[512];
	uint8_t Cmap[4096];
	uint32_t List;
	int32_t TexelCache; // ROM word address, -1 none; survives pictures

	// the program
	bool Active;
	SfxWait Wait;
	uint8_t WaitStage, StackSize;
	uint16_t Pc;
	uint16_t Stack[8];
	int64_t Time, Request; // chip clocks since GO
	int32_t WaitY;
	int32_t LoadLeft; // ROM reads a PLOAD still has to make
	SfxPort Port[2]; // ROM, cart RAM
	uint32_t LoadFrom, MemValue;
	SfxInstr WaitInstr;

	// the picture
	int32_t W, H, Layout, Y;
	uint32_t FrameBase;
	bool Rendering, LineOpen;
	int32_t Depth[512];
	uint8_t Slot[512];
	int32_t LastUse[128];
	uint16_t Cuts[32];
	int32_t CutCount;
	int64_t SpanFree, SpanStarts[4];
	SfxLine Lines[8];
	int32_t LinesEnded, LinesResolved, LinesStored; // counts since line 0

	// the job
	uint8_t Error, Done;
	int32_t Submitted, Kept, Dropped, Peak;
	uint32_t RomUsed, RamUsed;
	uint64_t Instructions;
	uint32_t RomPast; // the first ROM offset read past the image's end, 0 none
	uint32_t Broken; // rules of SPEC_GP section 5 broken (a program bug)
	int64_t SceneClocks;
	uint8_t Perf[16]; // the registers: the last finished job
	int64_t Clocks;
	int64_t Quiet; // the 65816 may write cart RAM from this clock on; INT64_MAX: an error is still unread
};

// The regular slot patterns of the reference (SPEC_GP section 8). 0 is not one of them: it
// stands for slots that come from somewhere else, the console's bus or a list.
constexpr const char* SfxPatternNames[] = { "bus", "console", "console-wram", "floor", "floor-2", "floor-no-dma", "none" };
constexpr int SfxPatterns = 7;
constexpr int SfxNoSlots = 6; // not the reference's: no slot ever, so that a job ends with error 6
enum SfxMemory { SfxRom = 1, SfxRam = 2 };

// The first slot of a memory at or after clock t; clock 0 starts a display frame
int64_t SfxNextRegularSlot(int pattern, SfxMemory memory, int64_t t);

class SfxCore
{
private:
	const uint8_t* _rom = nullptr;
	uint32_t _romSize = 0;
	uint8_t* _ram = nullptr;
	SfxInstr _prog[SfxProgWords];

	uint32_t RomByte(uint32_t a)
	{
		if(a < _romSize) {
			return _rom[a];
		}
		S.RomPast = S.RomPast ? S.RomPast : a; // 0 in the models only: content must not rely on it
		return 0;
	}
	uint32_t Rom16(uint32_t a) { return RomByte(a) | RomByte(a + 1) << 8; }

	// SfxGp.cpp
	bool RunProgram(int64_t until);
	void EndMemory(int64_t t);
	int32_t PortIn(uint32_t port, uint32_t i);
	void PortOut(uint32_t port, uint32_t i, int32_t v);
	void ActWrite(uint32_t a, int32_t v);
	void RaiseError(int code);
	void Halt();
	bool LineReady();
	void FinishJob();
	void Advance(int64_t until);
	int64_t Deadline() const;
	void ForgetTexels(int64_t t);
	bool Asks(int memory, int64_t& request, bool& write, uint32_t& addr, uint8_t& value) const;
	void Serve(int memory, int64_t t);
	void Stop();

	// SfxPixel.cpp
	void BeginLine(int32_t y);
	void Span(int32_t v);
	void EndLine();
	void ResolvePixels(SfxLine& l, uint8_t* out);
	void PlaceBytes(SfxLine& l, const uint8_t* out);
	bool RunResolve();
	bool RunStore();

public:
	SfxState S;

	void Init(const uint8_t* rom, uint32_t romSize, uint8_t* ram);
	void Reset(int64_t t); // the RESET bit at clock t; stores and the loaded program keep their contents
	void DecodeProgram(); // after Prog changed (a loaded state)
	void Go(int64_t t); // t: the present on the clock of the job before
	void Abort(int64_t t);
	// ABORT_WAIT starts at clock t. A write (or GO) that begins at t, with the chip idle, is too early?
	// After an error it is always too early until the 65816 has read STATUS; the wait starts there.
	void StartWait(int64_t t) { S.Quiet = t + SfxAbortWait; }
	bool Unread() const { return S.Quiet == INT64_MAX; }
	bool TooEarly(int64_t t) const { return !S.Active && t < S.Quiet; }
	void Settle();      // serves what outlived a job at once

	bool Busy() const { return S.Active; }
	bool Pending() const { return S.Port[0].Late || S.Port[1].Late; } // needs slots though idle
	uint8_t Status() const { return (S.Active ? 1 : 0) | S.Done << 1 | (S.Error ? 0x40 : 0); }

	// Everything that starts at or before clock t and needs no slot after it. BUSY clears at the
	// job's last clock, not before.
	void Run(int64_t t);
	// A slot at clock t of each memory in the mask (SfxMemory): at most one access of each.
	// Also between jobs, on the clock of the last one, while something is Pending
	void Grant(int64_t t, int memories);
};
