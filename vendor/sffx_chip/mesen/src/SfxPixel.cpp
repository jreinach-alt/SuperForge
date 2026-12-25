// SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
// Spans, resolve, output (docs/SPEC_PIXEL.md; the executable contract is ref/chip.py).
#include "SfxCore.h"

static constexpr uint8_t Bayer[4][4] = { { 0, 8, 2, 10 }, { 12, 4, 14, 6 }, { 3, 11, 1, 9 }, { 15, 7, 13, 5 } };
static constexpr int CutBase = 384, CutMax = 32;
static constexpr int64_t AddrClk = 16, RunClk = 14, SpanClk = 3;
static constexpr int64_t TailClk = 20; // last texel of a cutout line to its first byte

static int64_t Later(int64_t a, int64_t b) { return a > b ? a : b; }

void SfxCore::BeginLine(int32_t y)
{
	if(y == 0) {
		S.SceneClocks = S.Time;
		S.Rendering = true;
		S.LineOpen = false;
		S.LinesEnded = S.LinesResolved = S.LinesStored = 0;
		S.SpanFree = S.Time;
		S.Y = -1;
		for(int i = 0; i < 128; i++) {
			S.LastUse[i] = -9;
		}
		for(int i = 0; i < 4; i++) {
			S.SpanStarts[i] = 0;
		}
	}
	if(y != S.Y + 1 || S.LineOpen || !S.Rendering) {
		S.Broken++;
	}
	S.Y = y;
	S.LineOpen = true;
	S.CutCount = 0;
	memset(S.Depth, 0, sizeof(S.Depth));
	memset(S.Slot, 0, sizeof(S.Slot));
}

void SfxCore::Span(int32_t v)
{
	if(!S.LineOpen) {
		S.Broken++;
		return;
	}
	int32_t* T = S.Act + ((v & 127) << 4);
	int32_t xl = T[12], xr = T[14];
	uint32_t q = (uint32_t)T[10];
	T[12] = (int32_t)((uint32_t)xl + (uint32_t)T[13]);
	T[14] = (int32_t)((uint32_t)xr + (uint32_t)T[15]);
	T[10] = (int32_t)(q + (uint32_t)T[11]);
	int32_t xs = xl >> 16, xe = xr >> 16;
	xs = xs < 0 ? 0 : xs;
	xe = xe > S.W ? S.W : xe;
	if(xs >= xe) {
		return;
	}
	uint32_t qx = (uint32_t)T[9];
	S.LastUse[v & 127] = S.Y;
	q += (uint32_t)xs * qx;

	if(v >> 9 & 1) {
		if(S.CutCount == CutMax) {
			RaiseError(5);
			return;
		}
		int n = CutBase + 64 * (S.Y & 1) + 2 * S.CutCount;
		S.Tri[n] = (v & 127) | xs << 8 | (xe - 1) << 16;
		S.Tri[n + 1] = (int32_t)q;
		S.Cuts[S.CutCount++] = n;
		return;
	}

	S.Time = Later(S.Time, S.SpanStarts[0]); // a free queue entry
	int64_t start = Later(S.Time, S.SpanFree);
	S.SpanStarts[0] = S.SpanStarts[1];
	S.SpanStarts[1] = S.SpanStarts[2];
	S.SpanStarts[2] = S.SpanStarts[3];
	S.SpanStarts[3] = start;
	S.SpanFree = start + (xe - xs) + SpanClk;
	for(int32_t x = xs; x < xe; x++) {
		int32_t z = (int32_t)q < 0 ? 0 : (int32_t)(q >> 7);
		if(z > S.Depth[x]) {
			S.Depth[x] = z;
			S.Slot[x] = v & 127;
		}
		q += qx;
	}
}

void SfxCore::EndLine()
{
	if(!S.LineOpen) {
		S.Broken++;
		return;
	}
	S.LineOpen = false;
	SfxLine& l = S.Lines[S.LinesEnded & 7];
	uint8_t out[512];
	l.OpCount = l.OpPos = l.Bytes = l.BytePos = 0;
	l.Width = S.W;
	l.Resolving = l.Storing = l.Asked = l.Under = false;
	l.Known = 0;
	l.Ended = Later(S.Time, S.SpanFree);
	ResolvePixels(l, out);
	PlaceBytes(l, out);
	S.LinesEnded++;
}

namespace
{
	struct Planes
	{
		uint32_t S0, Sx, T0, Tx, L0, Lx, Base;
		uint8_t Flat, Lw, Lh, Kind;
		bool Cs, Ct;

		Planes(const int32_t* T, uint32_t y)
		{
			uint32_t b = (uint32_t)T[8];
			S0 = (uint32_t)T[0] + y * (uint32_t)T[2];
			Sx = (uint32_t)T[1];
			T0 = (uint32_t)T[3] + y * (uint32_t)T[5];
			Tx = (uint32_t)T[4];
			L0 = (uint32_t)(T[8] >> 14) + y * (uint32_t)(T[6] >> 16);
			Lx = (uint32_t)(int32_t)(int16_t)T[6];
			Base = (uint32_t)T[7] & 0xFFFFFF;
			Flat = (uint32_t)T[7] >> 24;
			Lw = b & 15;
			Lh = b >> 4 & 15;
			Cs = b >> 8 & 1;
			Ct = b >> 9 & 1;
			Kind = b >> 10 & 3;
		}

		static uint32_t Coord(uint32_t p, int32_t d, int lg, bool clamp)
		{
			int32_t s = (int32_t)p;
			int64_t c = s < 0 ? 0 : ((int64_t)s << 3) / d;
			c = c > 4095 ? 4095 : c;
			int64_t top = ((int64_t)1 << lg) - 1;
			return (uint32_t)(clamp ? (c < top ? c : top) : (c & top));
		}

		uint32_t Texel(uint32_t x, int32_t d) const
		{
			uint32_t si = Coord(S0 + x * Sx, d, Lw, Cs), ti = Coord(T0 + x * Tx, d, Lh, Ct);
			return (Base + (ti << Lw) + si) & 0xFFFFFF;
		}

		uint32_t Row(uint32_t x, int bayer) const
		{
			int32_t v = (int32_t)((L0 + x * Lx) << 14) >> 22; // 18 bits signed, 8 of them fraction
			v = v < 0 ? 0 : v > 255 ? 255 : v;
			v = (v + bayer) >> 4;
			return (uint32_t)(v > 15 ? 15 : v) << 8;
		}
	};
}

void SfxCore::ResolvePixels(SfxLine& l, uint8_t* out)
{
	const uint8_t* bay = Bayer[S.Y & 3];
	uint8_t* op = l.Ops;
	int32_t cache = l.Held = S.TexelCache;

	auto fetch = [&](uint32_t adr) {
		if((int32_t)(adr >> 1) == cache) {
			*op++ = PixHit;
		} else {
			cache = (int32_t)(adr >> 1);
			*op++ = PixFetch;
		}
		return RomByte(adr);
	};

	int32_t x = 0;
	while(x < S.W) {
		if(S.Depth[x] == 0) {
			out[x++] = 0;
			*op++ = PixPlain;
			continue;
		}
		uint8_t k = S.Slot[x];
		Planes p(S.Act + (k << 4), S.Y);
		*op++ = PixRun;
		for(; x < S.W && S.Depth[x] && S.Slot[x] == k; x++) {
			uint32_t texel = p.Flat;
			if(p.Kind == 1) {
				*op++ = PixPlain;
			} else {
				texel = fetch(p.Texel(x, S.Depth[x]));
			}
			out[x] = S.Cmap[p.Row(x, bay[x & 3]) | texel];
		}
	}

	// the cutout pixel that entered the fetch step last: x, its depth, the depth it met
	uint32_t overX = UINT32_MAX;
	int32_t overDepth = 0, overMet = 0;
	for(int c = 0; c < S.CutCount; c++) {
		uint32_t w0 = (uint32_t)S.Tri[S.Cuts[c]], a = (uint32_t)S.Tri[S.Cuts[c] + 1];
		uint32_t k = w0 & 127, xe = w0 >> 16 & 255;
		Planes p(S.Act + (k << 4), S.Y);
		uint32_t qx = (uint32_t)S.Act[k << 4 | 9];
		*op++ = PixRun;
		for(uint32_t cx = w0 >> 8 & 255; cx <= xe; cx++, a += qx) {
			int32_t d = (int32_t)a < 0 ? 0 : (int32_t)(a >> 7);
			if(cx == overX && overMet < d && d <= overDepth) {
				*op++ = PixUnder; // hidden if that texel is opaque, else visible
			}
			if(d <= S.Depth[cx]) {
				*op++ = PixFail;
				continue;
			}
			overX = cx;
			overDepth = d;
			overMet = S.Depth[cx];
			uint32_t texel = fetch(p.Texel(cx, d));
			if(texel) {
				out[cx] = S.Cmap[p.Row(cx, bay[cx & 3]) | texel];
				S.Depth[cx] = d;
			}
		}
	}
	if(S.CutCount) {
		*op++ = PixClear;
	}
	S.TexelCache = cache;
	l.OpCount = (int32_t)(op - l.Ops);
}

void SfxCore::PlaceBytes(SfxLine& l, const uint8_t* out)
{
	uint32_t row = S.Y & 7, first = (uint32_t)(S.Y >> 3) * (S.W >> 3);
	int planes = S.Layout == 1 ? 4 : 8;
	int n = 0;
	for(int c = 0; c < S.W >> 3; c++) {
		const uint8_t* px = out + c * 8;
		uint32_t tile = first + c;
		if(S.Layout == 2) {
			for(int i = 0; i < 8; i++) {
				l.Addr[n] = (S.FrameBase + tile * 64 + row * 8 + i) & 0x7FFFF;
				l.Data[n++] = px[i];
			}
			continue;
		}
		for(int b = 0; b < planes; b++) {
			uint8_t v = 0;
			for(int i = 0; i < 8; i++) {
				v = v << 1 | (px[i] >> b & 1);
			}
			l.Addr[n] = (S.FrameBase + tile * planes * 8 + (b >> 1) * 16 + row * 2 + (b & 1)) & 0x7FFFF;
			l.Data[n++] = v;
		}
	}
	l.Bytes = n;
}

// ---- the clock of the two stages ------------------------------------------------

// Up to the next ROM access or the end of what can start; true when something changed
bool SfxCore::RunResolve()
{
	bool moved = false;
	while(S.LinesResolved < S.LinesEnded) {
		int32_t n = S.LinesResolved;
		SfxLine& l = S.Lines[n & 7];
		if(!l.Resolving) {
			if(n >= 2 && S.LinesStored < n - 1) {
				return moved; // the colour buffer is not free
			}
			int64_t t = l.Ended;
			if(n >= 1) {
				t = Later(t, S.Lines[(n - 1) & 7].Resolved);
			}
			if(n >= 2) {
				t = Later(t, S.Lines[(n - 2) & 7].Stored);
			}
			l.AddrFree = l.FetchFree = t;
			l.Resolving = moved = true;
		}
		if(l.Asked) {
			return moved;
		}
		int64_t ta = l.AddrFree, tf = l.FetchFree;
		while(l.OpPos < l.OpCount && !l.Asked) {
			uint8_t op = l.Ops[l.OpPos];
			if(op == PixFail || op == PixHit || op == PixFetch) { // SPEC_PIXEL section 8
				l.Known = l.Under ? tf + 1 : l.Known ? l.Known + 1 : 0;
				l.Under = false;
				if(op != PixFail) {
					ta = Later(ta, l.Known);
					l.Known = 0;
				}
			}
			switch(op) {
				case PixRun: ta += RunClk; l.Known = 0; break;
				case PixUnder: l.Under = true; break;
				case PixPlain: ta = Later(ta + 1, tf); tf = ta + 1; break;
				case PixHit: ta = Later(ta + AddrClk, tf); tf = ta + 1; break;
				case PixFail: ta = Later(ta + 1, l.Known); break;
				case PixClear: ta += l.Width; tf += TailClk; break;
				case PixFetch: ta = Later(ta + AddrClk, tf); l.Asked = true; break;
			}
			l.OpPos += l.Asked ? 0 : 1; // a fetch ends in Grant()
			moved = true;
		}
		l.AddrFree = ta;
		l.FetchFree = tf;
		if(l.Asked) {
			return moved;
		}
		l.Resolved = Later(ta, tf);
		S.LinesResolved++;
		moved = true;
	}
	return moved;
}

bool SfxCore::RunStore()
{
	bool moved = false;
	while(S.LinesStored < S.LinesResolved) {
		int32_t n = S.LinesStored;
		SfxLine& l = S.Lines[n & 7];
		if(!l.Storing) {
			l.Stored = n ? Later(l.Resolved, S.Lines[(n - 1) & 7].Stored) : l.Resolved;
			l.Storing = moved = true;
		}
		if(l.BytePos < l.Bytes) {
			return moved;
		}
		S.LinesStored++;
		moved = true;
	}
	return moved;
}
