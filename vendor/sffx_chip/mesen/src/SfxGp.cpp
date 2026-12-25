// SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
// The geometry processor (docs/SPEC_GP.md; the executable contract is ref/gp.py), and the
// scheduling of the three units.
#include "SfxCore.h"

const uint64_t SfxDefaultProgram[SfxProgWords] = {
#include "SfxDefaultGp.inc"
};

static constexpr int64_t RomClk = 10, RamClk = 8;
static constexpr int64_t PortClk[2] = { RomClk, RamClk };

static SfxInstr Decode(uint64_t w)
{
	SfxInstr i;
	i.Op = (w >> 30) & 63;
	i.D = (w >> 21) & 511;
	i.A = (w >> 12) & 511;
	i.B = (w >> 3) & 511;
	i.M = w & 7;
	i.Simm = (i.B & 256) ? (int16_t)(i.B - 512) : (int16_t)i.B;
	i.Target = i.D | (i.M & 4) << 7;
	return i;
}

void SfxCore::DecodeProgram()
{
	for(int i = 0; i < SfxProgWords; i++) {
		_prog[i] = Decode(S.Prog[i]);
	}
}

void SfxCore::Init(const uint8_t* rom, uint32_t romSize, uint8_t* ram)
{
	_rom = rom;
	_romSize = romSize;
	_ram = ram;
	memset(&S, 0, sizeof(S));
	S.TexelCache = -1;
	memcpy(S.Prog, SfxDefaultProgram, sizeof(S.Prog)); // power-on; only a PLOAD changes it later
	DecodeProgram();
	Stop();
}

void SfxCore::Reset(int64_t t)
{
	Abort(t);
	memset(S.Data, 0, sizeof(S.Data));
	S.Error = S.Done = 0;
}

void SfxCore::Stop()
{
	S.Active = S.Rendering = S.LineOpen = false;
	S.Wait = SfxWait::Halted;
	S.LinesEnded = S.LinesResolved = S.LinesStored = 0;
	S.LoadLeft = 0;
	for(SfxPort& p : S.Port) {
		if(p.TooLate) {
			p.Free = p.Request;
			p.TooLate = false;
		}
	}
}

// What a memory is asked for at present, in the job. request: the clock it was first asked, also
// when an older access is still in the way: error 6 counts from there
bool SfxCore::Asks(int memory, int64_t& request, bool& write, uint32_t& addr, uint8_t& value) const
{
	if(!S.Active) {
		return false;
	}
	write = false;
	if(memory == 0) {
		const SfxLine& l = S.Lines[S.LinesResolved & 7];
		if(S.LinesResolved < S.LinesEnded && l.Asked) {
			request = l.AddrFree;
		} else if(S.Wait == SfxWait::Rom) {
			request = S.Request;
		} else {
			return false;
		}
	} else {
		const SfxLine& l = S.Lines[S.LinesStored & 7];
		if(S.LinesStored < S.LinesResolved && l.Storing) {
			request = l.Stored;
			write = true;
			addr = l.Addr[l.BytePos];
			value = l.Data[l.BytePos];
		} else if(S.Wait == SfxWait::Ram) {
			request = S.Request;
			write = S.WaitInstr.Op == 0x21;
			addr = (uint32_t)S.Data[S.WaitInstr.A] & 0x7FFFF;
			value = (uint8_t)S.Data[S.WaitInstr.B];
		} else {
			return false;
		}
	}
	return true;
}

// The texel word cache of a job cut short: ended lines are worked out ahead, and what they
// would have fetched is not there. A line that has begun to fetch leaves it empty (the circuit
// keeps the word if no fetch is under way just then; that is worth one fetch's clocks)
void SfxCore::ForgetTexels(int64_t t)
{
	if(!S.Active || S.LinesResolved == S.LinesEnded) {
		return;
	}
	const SfxLine& l = S.Lines[S.LinesResolved & 7];
	const SfxPort& p = S.Port[0];
	bool fetched = l.Asked && l.AddrFree <= t && !p.Late && p.Free <= t;
	for(int i = 0; i < l.OpPos; i++) {
		fetched |= l.Ops[i] == PixFetch;
	}
	S.TexelCache = fetched ? -1 : l.Held;
}

void SfxCore::Abort(int64_t t)
{
	ForgetTexels(t);
	for(int m = 0; m < 2; m++) {
		SfxPort& p = S.Port[m];
		int64_t request;
		bool write;
		uint32_t addr = 0;
		uint8_t value = 0;
		// with an older request still out, the new job has made none
		if(!p.Late && !p.TooLate && Asks(m, request, write, addr, value) && request <= t && p.Free <= t) {
			p.Late = true;
			p.Request = request < p.Free ? p.Free : request;
			p.Write = write;
			p.Addr = addr;
			p.Value = value;
		}
	}
	Stop();
}

void SfxCore::Settle()
{
	SfxPort& ram = S.Port[1];
	if(ram.Late && ram.Write) {
		_ram[ram.Addr] = ram.Value;
	}
	S.Port[0] = S.Port[1] = {};
}

void SfxCore::Go(int64_t t)
{
	Abort(t);
	for(SfxPort& p : S.Port) {
		p.Free = p.Free > t ? p.Free - t : 0;
		p.Request -= t;
	}
	S.Quiet = Unread() ? SfxAbortWait : S.Quiet - t; // unread: this GO shows that the clock runs
	S.Active = true;
	S.Wait = SfxWait::None;
	S.Pc = 0;
	S.StackSize = 0;
	S.Time = 0;
	S.Data[0] = S.Data[511] = 0;
	S.Error = S.Done = 0;
	S.Submitted = S.Kept = S.Dropped = S.Peak = 0;
	S.RomUsed = S.RamUsed = 0;
	S.Instructions = 0;
	S.Broken = 0;
	S.RomPast = 0;
	S.SceneClocks = 0;
}

void SfxCore::RaiseError(int code)
{
	if(!S.Error) {
		S.Error = code & 15;
	}
}

void SfxCore::Halt()
{
	S.Wait = SfxWait::Halted;
}

static void Put(uint8_t* p, int64_t v, int bytes)
{
	int64_t top = ((int64_t)1 << bytes * 8) - 1;
	v = v < 0 ? 0 : v > top ? top : v;
	for(int i = 0; i < bytes; i++) {
		p[i] = (uint8_t)(v >> i * 8);
	}
}

void SfxCore::FinishJob()
{
	S.Active = S.Rendering = false;
	S.Clocks = S.Time;
	if(S.Error) { // one byte more may still land, and the job's end gives no bound for when
		S.Quiet = INT64_MAX;
	}
	Put(S.Perf + 0, S.Clocks >> 4, 3);
	Put(S.Perf + 3, S.Peak, 1);
	Put(S.Perf + 4, S.Submitted, 2);
	Put(S.Perf + 6, S.Kept, 2);
	Put(S.Perf + 8, S.Dropped, 2);
	Put(S.Perf + 10, S.RomUsed, 3);
	Put(S.Perf + 13, S.RamUsed, 3);
}

// ---- time ----------------------------------------------------------------

void SfxCore::Advance(int64_t until)
{
	bool moved = true;
	while(moved) {
		moved = RunProgram(until);
		moved |= RunResolve();
		moved |= RunStore();
	}
}

// When the oldest request that is still not served runs out of patience
int64_t SfxCore::Deadline() const
{
	// all of them, not Asks(): that names one a memory, the next to be served
	int64_t t = INT64_MAX - SfxPatience;
	auto ask = [&](bool asks, int64_t request) { t = asks && request < t ? request : t; };
	const SfxLine& texture = S.Lines[S.LinesResolved & 7];
	const SfxLine& store = S.Lines[S.LinesStored & 7];
	ask(S.Wait == SfxWait::Rom || S.Wait == SfxWait::Ram, S.Request);
	ask(S.LinesResolved < S.LinesEnded && texture.Asked, texture.AddrFree);
	ask(S.LinesStored < S.LinesResolved && store.Storing, store.Stored);
	return t + SfxPatience;
}

void SfxCore::Run(int64_t t)
{
	while(S.Active) {
		int64_t end = Deadline();
		end = end < t ? end : t;
		Advance(end);
		if(S.Wait == SfxWait::Halted && S.LinesStored == S.LinesEnded) {
			if(S.Time <= t) {
				FinishJob();
			}
			return;
		}
		int64_t dead = Deadline();
		if(dead <= end) { // error 6: everything stops where it is
			RaiseError(6);
			Abort(dead);
			S.Time = dead;
			FinishJob();
			return;
		}
		if(end == t) {
			return;
		}
	}
}

void SfxCore::Grant(int64_t t, int memories)
{
	Run(t);
	if(memories & SfxRom) {
		Serve(0, t);
	}
	if(memories & SfxRam) {
		Serve(1, t);
	}
}

// A slot of one memory. The shell starts a write from the request it latched the clock
// before: a write does not get a slot in the clock of its request
void SfxCore::Serve(int memory, int64_t t)
{
	SfxPort& p = S.Port[memory];
	const int64_t end = t + PortClk[memory];
	if(p.Late) {
		if(p.Request + p.Write <= t) {
			if(p.Write) {
				_ram[p.Addr] = p.Value;
			}
			p.Late = false;
			p.Free = end;
		}
		return;
	}

	int64_t request;
	bool write;
	uint32_t addr;
	uint8_t value;
	if(p.TooLate || !Asks(memory, request, write, addr, value)) {
		return;
	}
	if((request < p.Free ? p.Free : request) + write > t) {
		return; // not asked yet, or an older access is not over
	}
	if(end > request + SfxPatience) { // the job will not see it end; a write is made all the same
		p.TooLate = true;
		p.Request = end; // Stop() makes it Free: until then the request keeps its deadline
		if(write) {
			_ram[addr] = value;
		}
		return;
	}

	p.Free = end;
	// The pixel pipelines come before the program; by the rules both never ask at once
	if(memory == 0) {
		S.RomUsed++;
		SfxLine& l = S.Lines[S.LinesResolved & 7];
		if(S.LinesResolved < S.LinesEnded && l.Asked) {
			l.FetchFree = end;
			l.Asked = false;
			l.OpPos++;
		} else {
			EndMemory(t);
		}
	} else {
		S.RamUsed++;
		SfxLine& l = S.Lines[S.LinesStored & 7];
		if(S.LinesStored < S.LinesResolved && l.Storing) {
			_ram[addr] = value;
			l.BytePos++;
			l.Stored = end;
		} else {
			EndMemory(t);
		}
	}
}

int64_t SfxNextRegularSlot(int pattern, SfxMemory memory, int64_t t)
{
	constexpr int64_t Line = 5456, Frame = Line * 262, NoDma = 961 * Line / 10;
	constexpr int Before = 67, Cycles = 165; // cycles before the refresh pause, in a line
	constexpr int Window[3][2] = { { 1, 5632 }, { 185, 5632 }, { 226, 5120 } };

	int64_t frame = t / Frame, line = t % Frame / Line, o = t % Line;
	int k = (int)(o < 32 * Before ? o / 32 : o < 2304 ? Before : Before + (o - 2304) / 32);
	while(true) {
		if(k >= Cycles) {
			k = 0;
			line++;
		}
		if(line >= 262) {
			line = 0;
			frame++;
		}
		int64_t at = line * Line + (k < Before ? 32 * k : 2304 + 32 * (k - Before));
		int slots;
		if(pattern >= 3) {
			slots = pattern == 4 ? 2 : pattern == 5 && at < NoDma ? 0 : 1;
		} else {
			bool dma = false;
			for(auto& w : Window) {
				int64_t n = (line - w[0]) * Cycles + k;
				dma |= n >= 0 && n < w[1];
			}
			slots = memory == SfxRam ? (dma ? 1 : 2) : (dma || pattern == 2 ? 2 : 1);
		}
		for(int i = 0; i < slots; i++) {
			int64_t slot = frame * Frame + at + 16 * i;
			if(slot >= t) {
				return slot;
			}
		}
		k++;
	}
}

// A memory instruction's access happened at clock t
void SfxCore::EndMemory(int64_t t)
{
	const SfxInstr& i = S.WaitInstr;
	uint32_t a = (uint32_t)S.Data[i.A];

	if(S.LoadLeft) { // PLOAD
		S.Time = S.Request = t + RomClk;
		if(--S.LoadLeft == 0) {
			for(int k = 0; k < SfxProgWords; k++) {
				uint32_t p = S.LoadFrom + 6 * k;
				S.Prog[k] = Rom16(p) | (uint64_t)Rom16(p + 2) << 16 | (uint64_t)(Rom16(p + 4) & 15) << 32;
			}
			DecodeProgram();
			S.Pc = 0;
			S.StackSize = 0;
			S.Data[511] = 1;
			S.Wait = SfxWait::None;
		}
		return;
	}

	uint32_t v = 0, step = 1;
	switch(i.Op) {
		case 0x1D: v = Rom16(a & 0xFFFFFE); step = 2; break;
		case 0x1E: v = (uint32_t)(int32_t)(int16_t)Rom16(a & 0xFFFFFE); step = 2; break;
		case 0x1F:
			if(S.WaitStage == 0) {
				S.WaitStage = 1;
				S.MemValue = Rom16(a & 0xFFFFFE);
				S.Request = t + RomClk;
				return;
			}
			v = S.MemValue | Rom16((a & 0xFFFFFE) + 2) << 16;
			step = 4;
			break;
		case 0x20: v = _ram[a & 0x7FFFF]; break;
		case 0x21: _ram[a & 0x7FFFF] = (uint8_t)S.Data[i.B]; break;
	}
	if((i.M & 1) && i.A) {
		S.Data[i.A] = (int32_t)(a + step);
	}
	if(i.Op != 0x21 && i.D) {
		S.Data[i.D] = (int32_t)v;
	}
	S.Time = t + (i.Op >= 0x20 ? RamClk : RomClk);
	S.Wait = SfxWait::None;
}

// ---- the program ------------------------------------------------------------

static int32_t Divide(int32_t a, int32_t b, int k)
{
	if(b == 0) {
		return a >= 0 ? INT32_MAX : INT32_MIN;
	}
	int64_t q = (int64_t)a * ((int64_t)1 << k) / b;
	return q > INT32_MAX ? INT32_MAX : q < INT32_MIN ? INT32_MIN : (int32_t)q;
}

bool SfxCore::RunProgram(int64_t until)
{
	static constexpr int MulShift[8] = { 0, 4, 8, 14, 16, 24, 0, 0 };
	static constexpr int DivShift[4] = { 0, 16, 24, 30 };
	static constexpr int DivClocks[4] = { 36, 52, 60, 66 };

	bool moved = false;
	if(S.Wait == SfxWait::Line || S.Wait == SfxWait::Sync) {
		moved = LineReady();
	}

	int32_t* D = S.Data;
	while(S.Wait == SfxWait::None && S.Time <= until) {
		moved = true;
		const SfxInstr& i = _prog[S.Pc];
		S.Pc = (S.Pc + 1) & 1023;
		S.Instructions++;
		S.Time += 3;

		const int32_t A = D[i.A];
		const uint32_t ua = (uint32_t)A;
		const int32_t B = (i.M & 1) ? i.Simm : D[i.B];
		const uint32_t ub = (uint32_t)B;
		uint32_t v;

		switch(i.Op) {
			case 0x00: Halt(); continue;
			case 0x01: v = (uint32_t)i.A << 9 | i.B; v = (v ^ 0x20000) - 0x20000; break;
			case 0x02: v = ((uint32_t)i.A << 9 | i.B) << 14; break;
			case 0x03: v = ua + ub; break;
			case 0x04: v = ua - ub; break;
			case 0x05: v = ua & ub; break;
			case 0x06: v = ua | ub; break;
			case 0x07: v = ua ^ ub; break;
			case 0x08: v = (uint32_t)(A < B ? A : B); break;
			case 0x09: v = (uint32_t)(A > B ? A : B); break;
			case 0x0A: v = ua << (ub & 31); break;
			case 0x0B: v = ua >> (ub & 31); break;
			case 0x0C: v = (uint32_t)(A >> (ub & 31)); break;

			case 0x0D: {
				uint32_t n = ub & 63;
				v = n == 32 ? 0 : (n & 32) ? ua << (64 - n) : (uint32_t)(A >> n);
				break;
			}

			case 0x0E:
			case 0x0F: {
				uint32_t len = (i.B >> 5) + 1;
				v = (ua >> (i.B & 31)) & ((1u << len) - 1);
				if(i.Op == 0x0F && (v >> (len - 1))) {
					v -= 1u << len;
				}
				break;
			}

			case 0x10: v = ua ? (uint32_t)__builtin_clz(ua) : 32; break;

			case 0x11: {
				S.Time += 2;
				if(i.M == 6) {
					RaiseError(1);
					Halt();
					continue;
				}
				int64_t p = (int64_t)A * (i.M == 7 ? i.Simm : D[i.B]);
				v = (uint32_t)(p >> MulShift[i.M]);
				break;
			}

			case 0x12:
				S.Time += DivClocks[i.M & 3] - 3;
				v = (uint32_t)Divide(A, D[i.B], DivShift[i.M & 3]);
				break;

			case 0x13: S.Time++; v = (uint32_t)D[(i.A + (uint32_t)D[i.B]) & 511]; break;

			case 0x14: {
				S.Time++;
				uint32_t k = (i.D + (uint32_t)D[i.B]) & 511;
				if(k) {
					D[k] = A;
				}
				continue;
			}

			case 0x15: if(A == B) { S.Pc = i.Target; } continue;
			case 0x16: if(A != B) { S.Pc = i.Target; } continue;
			case 0x17: if(A < B) { S.Pc = i.Target; } continue;
			case 0x18: if(A >= B) { S.Pc = i.Target; } continue;
			case 0x19: S.Pc = i.Target; continue;

			case 0x1A:
				if(S.StackSize == 8) {
					RaiseError(1);
					Halt();
				} else {
					S.Stack[S.StackSize++] = S.Pc;
					S.Pc = i.Target;
				}
				continue;

			case 0x1B:
				if(S.StackSize == 0) {
					RaiseError(1);
					Halt();
				} else {
					S.Pc = S.Stack[--S.StackSize];
				}
				continue;

			case 0x1C: S.Pc = (i.Target + ua) & 1023; continue;

			case 0x1D:
			case 0x1E:
			case 0x1F:
			case 0x20:
			case 0x21:
				if(S.Rendering) {
					S.Broken++;
				}
				S.WaitInstr = i;
				S.WaitStage = 0;
				S.Request = S.Time;
				S.Wait = i.Op >= 0x20 ? SfxWait::Ram : SfxWait::Rom;
				continue;

			case 0x22:
				S.Time++;
				if(i.B == 86) { // SYNC
					S.WaitInstr = i;
					S.Wait = SfxWait::Sync;
					LineReady();
					continue;
				}
				v = (uint32_t)PortIn(i.B, ua >> 10 * (i.M & 3));
				break;

			case 0x23:
				PortOut(i.D, ua >> 10 * (i.M & 3), (i.M & 4) ? i.Simm : D[i.B]);
				continue;

			case 0x24:
				S.Time += 11;
				Span(A);
				continue;

			default:
				RaiseError(1);
				Halt();
				continue;
		}
		if(i.D) {
			D[i.D] = (int32_t)v;
		}
	}
	return moved;
}

// LBEG and SYNC: the line they wait for has left its stage
bool SfxCore::LineReady()
{
	if(S.Wait == SfxWait::Sync || S.WaitY == 0) {
		if(S.LinesStored < S.LinesEnded) {
			return false;
		}
		if(S.Wait == SfxWait::Line) {
			S.Wait = SfxWait::None;
			BeginLine(0);
			return true;
		}
		if(S.LinesEnded && S.Rendering) {
			int64_t t = S.Lines[(S.LinesEnded - 1) & 7].Stored;
			S.Time = t > S.Time ? t : S.Time;
		}
		S.Rendering = false;
		if(S.WaitInstr.D) {
			S.Data[S.WaitInstr.D] = 0;
		}
	} else {
		int32_t need = S.LinesEnded - 1; // lines out of resolve before this one may start
		if(S.LinesResolved < need) {
			return false;
		}
		if(need > 0) {
			int64_t t = S.Lines[(need - 1) & 7].Resolved;
			S.Time = t > S.Time ? t : S.Time;
		}
		BeginLine(S.WaitY);
	}
	S.Wait = SfxWait::None;
	return true;
}

int32_t SfxCore::PortIn(uint32_t port, uint32_t i)
{
	uint32_t w = port & 15;
	switch(port >> 4) {
		case 0: return S.Act[(i & 127) << 4 | w];
		case 1: return w < 3 && (i & 1023) < SfxVertices ? S.Vtx[i & 1023][w] : 0;
		case 2: return S.Tri[i & 511];
		case 3: return S.Lnk[i & 511];
		case 5: return w == 1 ? (int32_t)S.List : 0;
		case 6: return S.Act[i & 2047];
	}
	return 0;
}

void SfxCore::ActWrite(uint32_t a, int32_t v)
{
	if(S.Rendering && (a & 15) <= 9 && S.LastUse[a >> 4] > S.Y - 2) {
		S.Broken++;
	}
	S.Act[a] = v;
}

void SfxCore::PortOut(uint32_t port, uint32_t i, int32_t v)
{
	uint32_t w = port & 15;
	switch(port >> 4) {
		case 0: ActWrite((i & 127) << 4 | w, v); break;
		case 1: if(w < 3 && (i & 1023) < SfxVertices) { S.Vtx[i & 1023][w] = v; } break;
		case 2: S.Tri[i & 511] = v; break;
		case 3: S.Lnk[i & 511] = v & 0x3FFFF; break;
		case 4: S.Cmap[i & 4095] = (uint8_t)v; break;
		case 6: ActWrite(i & 2047, v); break;

		case 5:
			switch(w) {
				case 0: RaiseError(v & 15); break;
				case 2:
					S.WaitY = v;
					S.Wait = SfxWait::Line;
					LineReady();
					break;
				case 3: EndLine(); break;
				case 4:
					S.W = (v & 63) * 8;
					S.H = (v >> 8 & 63) * 8;
					S.Layout = v >> 16 & 3;
					break;
				case 5: S.FrameBase = (uint32_t)v & 0x7FFFF; break;
				case 7: S.Done |= v & 3; break;
				case 8: S.Submitted = v; break;
				case 9: S.Kept = v; break;
				case 10: S.Dropped = v; break;
				case 11: S.Peak = v; break;
				case 12:
					S.LoadFrom = (uint32_t)v & 0xFFFFFF;
					S.LoadLeft = 3072;
					S.Request = S.Time;
					S.Wait = SfxWait::Rom;
					break;
			}
			break;
	}
}
