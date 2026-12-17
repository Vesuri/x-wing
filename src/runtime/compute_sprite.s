; Native compute row (annotations/hle.csv kind compute; Secret Weapons of the
; Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py), on the
; generated state-block equates. Owner decision 2026-11-25 (docs/design.md,
; "P8 hand natives").
;
; rt_hle_sprite_decode: FRONTEND 1B58:007A (FRONTEND.OVL+174DA), the intro's
; sprite decoder, to its RETF at 1B58:00AB (+1750B). The sprite (the far pointer
; at [bp+6]) is a list of lines: a count word (0 ends the list; bit 0 set: the
; line is run-length coded; count >> 1 its length), then x and y words, added to
; [bp+0Ah] and [bp+0Ch]. Lines above [bp+10h] are skipped (the callee at
; 1B58:0351), the first below [bp+14h] ends the list, each line is clipped to
; [bp+0Eh]..[bp+12h] and copied to the destination (the far pointer 3A07:5DAA)
; at y * [bp+16h] + x; a coded line is decoded whole into the scratch buffer
; 3A07:5DAE first (a control byte: bit 0 set a run of the next byte, clear a
; literal; control >> 1 bytes) and its visible part copied from there.
;
; Here: the same walk in the original's order, in one pass over the sprite (the
; source through the EMS guard, rt_ems_ds, one frame page at a time), each line
; checked before it writes: a destination span past its window, a coded line
; past the scratch buffer's window or a scratch read past it, a control past the
; bytes its not drawn line has left. A line that fails continues in generated
; code at its head, 1B58:00AC (d7 = 3, the row's root loop head +1750C), with
; the registers the line before it leaves, recomputed by a replay of that line
; (`replay`); the first line, which the callee's walk enters at 1B58:00C2 with
; nothing yet written, declines (d7 = 0) instead, as does a control past its
; skipped line. A control past its drawn line's bytes continues at the control
; loop's head, 1B58:0131 (d7 = 4, +17591), the control unread, AX from a replay
; of the line to that head. At either head the original's next instruction sets
; the flags; the stack words and the scratch buffer are the original's there.
; At the end the stack words the original leaves below its frame (ENTER's
; BP and locals, the three pushes, the call's return word or the last drawn
; coded line's PUSH BX and PUSH DI), and the registers and flags as the
; original leaves them at the RETF (d7 = 1: the row's resume). Declined before
; any guard or write: DF or TF set, SP below 18h or above FFE8h, the stack at
; 9FFE8h or above, the destination's segment at A000h or above or its window
; (64 KiB, to A0000h) meeting the scratch buffer's, the driver's DS's (the word
; at DRV_DS_SLOT: the IRQ0 footprint's class G, the row's excludes, owner
; decision 2026-11-27) or the stack words and arguments, a source segment below
; D001h whose window meets the destination's, the scratch buffer's or the
; stack, the stack below the scratch buffer's start but reaching it. Code in
; the destination's window (the overlay area: FLIGHT's code where the frontend
; keeps its buffer) is written as the original writes it. A decline after
; guard calls changes no guest state (the guards only bring frame pages up to
; date).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_sprite_decode
	xdef	rt_hle_sprite_draw
	xdef	rt_hle_zoom_draw
	xdef	rt_hle_mirror_span
	xdef	rt_hle_mirror_unpack
	xref	rt_ems_ds
	ifd	XWING_INTRO_SPRITE_CENSUS
	include	"intro_sprite.i"
	xref	intro_sprite_targets
	xref	intro_sprite_scope
	endif

SEGD	equ	LOADSEG+$3a07		; DGROUP: the pointer, the scratch buffer
SCR	equ	$5dae			; the scratch buffer's offset
PTR	equ	SEGD*16+$5daa		; the destination's far pointer
RETW	equ	$00a5			; CALL 0351h's return word
X_LINE	equ	3			; d7: 1B58:00AC, the line loop's head (+1750C)
X_CTRL	equ	4			; d7: 1B58:0131, the control loop's head (+17591)

SAVED	equ	44			; d0-d5/a1-a5
L_HS	equ	0			; TOP - the entry's linear SS:SP
L_S	equ	4			; the entry's linear SS:SP
L_DS16	equ	8			; the sprite's segment * 16
L_ES16	equ	12			; the destination's segment * 16
L_OLIM	equ	16			; a destination span's end, at most (offset)
L_KMAX	equ	20			; the scratch buffer's bytes from SCR
L_KH	equ	24			; TOP - SEGD:SCR + 1
L_X	equ	32			; the arguments
L_Y	equ	34
L_XMIN	equ	36
L_YMIN	equ	38
L_XMAX	equ	40
L_YMAX	equ	42
L_STR	equ	44
L_SPRSI	equ	46
L_SPRDS	equ	48
L_ES	equ	50			; the destination
L_DI0	equ	52
L_DSE	equ	54			; DS at the entry
L_SIP	equ	56			; sign-extended SI at the line before's head
L_LBX	equ	60			; the drawn coded line's PUSH BX (its visible bytes)
L_LDI	equ	62			; and PUSH DI
L_LSI	equ	64			; [bp-4] as left
L_BX	equ	66			; BX and DX at the end
L_DX	equ	68
L_CNT	equ	70			; CX at an end past [bp+14h]
L_Y3	equ	72			; and its line's y
L_EXIT	equ	74			; 1: the end past [bp+14h]
L_PUSH	equ	75			; a coded line was drawn
L_RSTOP	equ	77			; replay: stop at the control head L_KSI/L_KBX
L_RAX	equ	78			; replay: the registers it leaves
L_RCX	equ	80
L_RDX	equ	82
L_RBX	equ	84
L_RDI	equ	86
L_RVIS	equ	88			; replay: a drawn coded line's PUSH BX, PUSH DI
L_RVDI	equ	90
L_KSI	equ	92			; replay: the control head's SI and BX
L_KBX	equ	94
L_XSI	equ	96			; an exit: SI, ES, SP below the entry's, d7
L_XES	equ	98
L_XSP	equ	100
L_XD7	equ	102
LOC	equ	104

; \1.b = the byte at DS:SI, SI + 1 (d6 SI, d7 the bytes left in the chunk, a0
; its host pointer + 1)
GETB	macro
	subq.l	#1,d7
	bpl.s	.g\@
	bsr	refill1
.g\@:	move.b	-(a0),\1
	addq.w	#1,d6
	endm
; \1.w = the word at DS:SI, SI + 2 (\2 scratch)
GETW	macro
	subq.l	#2,d7
	bmi.s	.s\@
	move.w	-(a0),\1
	addq.w	#2,d6
	bra.s	.e\@
.s\@:	addq.l	#2,d7
	GETB	\2
	GETB	\1
	lsl.w	#8,\1
	move.b	\2,\1
.e\@:
	endm
; A sprite header is a count and, when nonzero, its x and y coordinates.
; A contiguous header needs one window check; a split header uses GETW.
HEADER	macro
	cmp.l	#6,d7
	blt.s	.split\@
	move.w	-(a0),\1
	beq.s	.empty\@
	move.w	-(a0),\2
	move.w	-(a0),\3
	addq.w	#6,d6
	subq.l	#6,d7
	bra	.done\@
.empty\@:
	addq.w	#2,d6
	subq.l	#2,d7
	bra	\5
.split\@:
	GETW	\1,\4
	tst.w	\1
	beq	\5
	GETW	\2,\4
	GETW	\3,\4
.done\@:
	endm
; SI + \1.l (0-FFFFh), nothing read
SKIP	macro
	add.w	\1,d6
	sub.l	\1,d7
	suba.l	\1,a0
	endm
; \1.l = \2.w zero-extended
ZX	macro
	moveq	#0,\1
	move.w	\2,\1
	endm
; a destination span at offset d0.l of \1.l bytes: past L_OLIM, the line fails
DCHECK	macro
	add.l	\1,d0
	cmp.l	L_OLIM(a5),d0
	bhi	line_fail
	endm
; The census image counts attempted native work independently of timing.
CENSUS_SCOPE	macro
	ifd	XWING_INTRO_SPRITE_CENSUS
	move.l	intro_sprite_targets+4*\1,intro_sprite_scope
	endif
	endm
CENSUS_INC	macro
	ifd	XWING_INTRO_SPRITE_CENSUS
	move.l	a3,-(sp)
	movea.l	intro_sprite_scope,a3
	addq.l	#1,\1(a3)
	movea.l	(sp)+,a3
	endif
	endm
CENSUS_ADD	macro
	ifd	XWING_INTRO_SPRITE_CENSUS
	move.l	a3,-(sp)
	movea.l	intro_sprite_scope,a3
	add.l	\2,\1(a3)
	movea.l	(sp)+,a3
	endif
	endm
CENSUS_PACKET	macro
	ifd	XWING_INTRO_SPRITE_CENSUS
	move.l	a3,-(sp)
	movea.l	intro_sprite_scope,a3
	addq.l	#1,\1(a3,\2.w*4)
	movea.l	(sp)+,a3
	endif
	endm
; The common one- to three-byte copies fit in the chunk already held in a0.
; Reserve the bytes before storing. The bulk path also handles page splits.
; d4 is the length, with the same clobbers as copy.
COPY_SHORT	macro
	cmp.w	#3,d4
	bhi.s	.bulk\@
	sub.l	d4,d7
	bmi.s	.split\@
	add.w	d4,d6
	neg.w	d4
	jmp	.tail\@(pc,d4.w*2)
	move.b	-(a0),-(a1)
	move.b	-(a0),-(a1)
	move.b	-(a0),-(a1)
.tail\@:	bra.s	.done\@
.split\@:	add.l	d4,d7
.bulk\@:	bsr	copy
.done\@:
	endm
; d5 is the length and d4.b the value already read through GETB.
FILL_SHORT	macro
	cmp.w	#3,d5
	bhi.s	.bulk\@
	neg.w	d5
	jmp	.tail\@(pc,d5.w*2)
	move.b	d4,-(a1)
	move.b	d4,-(a1)
	move.b	d4,-(a1)
.tail\@:	bra.s	.done\@
.bulk\@:	bsr	fill
.done\@:
	endm
; declined if [\1, \2) and [\3, \4) meet (data registers)
APART	macro
	cmp.l	\2,\3
	bcc.s	.a\@
	cmp.l	\4,\1
	bcs	decline
.a\@:
	endm

	section	.text,code

rt_hle_sprite_decode:
	CENSUS_SCOPE	0
	tst.b	G_DF(a6)
	bne	sprite_no
	tst.b	G_TF(a6)
	bne	sprite_no
	movem.l	d0-d5/a1-a5,-(sp)
	lea	-LOC(sp),sp
	movea.l	sp,a5
	moveq	#0,d7
	move.w	G_SS(a6),d7
	lsl.l	#4,d7
	moveq	#0,d6
	move.w	d4,d6
	eori.w	#$7fff,d6		; SP
	cmp.l	#$18,d6
	bcs	decline
	cmp.l	#$ffe8,d6
	bhi	decline
	add.l	d6,d7
	cmp.l	#$9ffe8,d7
	bcc	decline
	move.l	d7,L_S(a5)
	movea.l	a6,a0
	suba.l	d7,a0
	move.l	a0,L_HS(a5)
	move.w	-5(a0),L_SPRSI(a5)	; [bp+6]
	move.w	-7(a0),L_SPRDS(a5)
	move.w	-9(a0),L_X(a5)		; [bp+0Ah]
	move.w	-$b(a0),L_Y(a5)
	move.w	-$d(a0),L_XMIN(a5)
	move.w	-$f(a0),L_YMIN(a5)
	move.w	-$11(a0),L_XMAX(a5)
	move.w	-$13(a0),L_YMAX(a5)
	move.w	-$15(a0),L_STR(a5)	; [bp+16h]
	movea.l	a6,a0
	suba.l	#PTR,a0
	move.w	-1(a0),L_DI0(a5)
	move.w	-3(a0),L_ES(a5)
	move.w	G_DS(a6),L_DSE(a5)
	moveq	#0,d0
	move.w	L_SPRDS(a5),d0
	lsl.l	#4,d0
	move.l	d0,L_DS16(a5)
	movea.l	a6,a0
	suba.l	#SEGD*16+SCR-1,a0
	move.l	a0,L_KH(a5)
	; the destination's window [d0, d1)
	moveq	#0,d0
	move.w	L_ES(a5),d0
	lsl.l	#4,d0
	move.l	d0,L_ES16(a5)
	move.l	#$a0000,d1
	sub.l	d0,d1
	bls	decline
	cmp.l	#$10000,d1
	bls.s	.ol
	move.l	#$10000,d1
.ol:	move.l	d1,L_OLIM(a5)
	add.l	d0,d1
	move.l	#SEGD*16+SCR,d2
	move.l	#SEGD*16+$10000,d3
	APART	d0,d1,d2,d3		; the scratch buffer's
	movea.l	a6,a0			; the driver's DS (the IRQ0 footprint's class G,
	suba.l	#DRV_DS_SLOT,a0		; annotations/hle.csv excludes G): its window
	moveq	#0,d2
	move.w	-1(a0),d2
	lsl.l	#4,d2
	move.l	d2,d3
	add.l	#$10000,d3
	APART	d0,d1,d2,d3
	move.l	L_S(a5),d2
	sub.l	#$18,d2
	move.l	d2,d3
	add.l	#$30,d3
	APART	d0,d1,d2,d3		; the stack words and arguments
	; a source window below D001h: apart from the destination, the scratch
	; buffer and the stack (d2, d3)
	cmp.w	#$d001,L_SPRDS(a5)
	bcc.s	.ems
	move.l	L_DS16(a5),d0		; its whole window: SI wraps at FFFFh
	move.l	d0,d1
	add.l	#$10000,d1
	APART	d0,d1,d2,d3
	move.l	L_ES16(a5),d2
	move.l	d2,d3
	add.l	L_OLIM(a5),d3
	APART	d0,d1,d2,d3
	move.l	#SEGD*16+SCR,d2
	move.l	#SEGD*16+$10000,d3
	APART	d0,d1,d2,d3
.ems:	; the scratch buffer: to the stack words, or its segment's end
	move.l	#$10000-SCR,L_KMAX(a5)
	move.l	L_S(a5),d2
	sub.l	#$18,d2
	move.l	d2,d3
	add.l	#$30,d3
	move.l	#SEGD*16+SCR,d0
	move.l	#SEGD*16+$10000,d1
	cmp.l	d1,d2
	bcc.s	.k
	cmp.l	d0,d3
	bls.s	.k
	cmp.l	d0,d2
	bcs	decline
	sub.l	d0,d2
	move.l	d2,L_KMAX(a5)
.k:
	move.w	L_SPRDS(a5),G_DS(a6)	; the guard's segment
	movem.l	LOC+8(a5),d2-d3		; DX BX at the entry
	lea	1(a6),a2
	suba.l	L_ES16(a5),a2		; destination origin for all rows
	clr.b	L_PUSH(a5)
	move.l	#$10000,L_SIP(a5)	; no previous line
	move.w	L_SPRSI(a5),L_LSI(a5)
	; The walk. d1 CX, d2 DX, d3 BX, d5 DI, d6 SI, a4 the line's SI at its
	; head; d0 d4 a1 scratch.
	move.w	L_SPRSI(a5),d6
	moveq	#0,d7			; the first read takes a chunk
	; 1B58:0351: the lines above [bp+10h]
.s:	movea.w	d6,a4
	HEADER	d1,d3,d2,d4,.e0
	add.w	L_X(a5),d3
	add.w	L_Y(a5),d2
	cmp.w	L_YMIN(a5),d2
	bge	.c2
	lsr.w	#1,d1
	bcs.s	.sc
	ZX	d4,d1
	SKIP	d4
	bra	.s
.sc:	tst.w	d1
	beq	.s
	moveq	#0,d0
	GETB	d0
	lsr.w	#1,d0
	bcs.s	.sr
	cmp.w	d1,d0
	bhi	walk_decline
	sub.w	d0,d1
	SKIP	d0
	bra	.sc
.sr:	cmp.w	d1,d0
	bhi	walk_decline
	sub.w	d0,d1
	moveq	#1,d4
	SKIP	d4
	bra	.sc
	; 1B58:00AC: the next line
.l:	move.l	a4,L_SIP(a5)
	movea.w	d6,a4
	HEADER	d1,d3,d2,d4,.e0
	add.w	L_X(a5),d3
	add.w	L_Y(a5),d2
.c2:	cmp.w	L_YMAX(a5),d2		; 1B58:00C2
	bgt	.e3
	move.w	d2,d5
	mulu.w	L_STR(a5),d5
	add.w	L_DI0(a5),d5		; DI
	moveq	#0,d2			; DX
	move.w	L_XMIN(a5),d0
	cmp.w	d0,d3
	bge.s	.x
	sub.w	d3,d0
	move.w	d0,d2
	add.w	d0,d3
.x:	add.w	d3,d5
	lsr.w	#1,d1
	bcs	.k1
	; a plain line (1B58:00E3)
	move.w	L_XMAX(a5),d0
	sub.w	d3,d0
	blt	.rs
	addq.w	#1,d0
	cmp.w	d2,d1
	ble	.rs
	sub.w	d2,d1
	ZX	d4,d2
	SKIP	d4
	moveq	#0,d2
	cmp.w	d0,d1
	ble.s	.rc
	sub.w	d0,d1
	move.w	d1,d2
	move.w	d0,d1
.rc:	ZX	d4,d1
	ZX	d0,d5
	movea.l	a2,a1
	suba.l	d0,a1
	DCHECK	d4
	CENSUS_INC	CENSUS_PLAIN_ROWS
	CENSUS_ADD	CENSUS_PLAIN_PIXELS,d4
	COPY_SHORT
	moveq	#0,d1			; CX after the REPs
	ZX	d4,d2
	SKIP	d4
	bra	.l
.rs:	ZX	d4,d1
	SKIP	d4
	bra	.l
	; a coded line (1B58:010F)
.k1:	move.w	L_XMAX(a5),d0
	sub.w	d3,d0
	blt	.ks
	addq.w	#1,d0
	cmp.w	d2,d1
	ble	.ks
	move.w	d1,d3
	sub.w	d2,d3
	cmp.w	d0,d3
	ble.s	.kb
	move.w	d0,d3
.kb:	; its checks before any write: the line within the scratch buffer's window,
	; the visible part's read from it, its destination span
	ZX	d4,d1
	cmp.l	L_KMAX(a5),d4
	bhi	line_fail
	; A negative CX would make the original REP MOVSW exceed its window.
	tst.w	d3
	bmi	line_fail
	ZX	d4,d3
	move.l	d2,d0			; clip within scratch; KMAX also bounds the offset
	add.l	d4,d0
	cmp.l	L_KMAX(a5),d0
	bhi	line_fail
	ZX	d0,d5
	DCHECK	d4
	CENSUS_INC	CENSUS_CODED_ROWS
	CENSUS_ADD	CENSUS_CODED_PIXELS,d4
	ifd	XWING_INTRO_SPRITE_CENSUS
	cmp.w	#8,d1
	bcs.s	.census_coded
	cmp.w	#127,d1
	bhi.s	.census_coded
	cmp.l	#2,d7
	blt.s	.census_coded
	moveq	#0,d0
	move.b	-1(a0),d0
	lsr.w	#1,d0
	bcc.s	.census_coded
	cmp.w	d1,d0
	bne.s	.census_coded
	CENSUS_INC	CENSUS_SINGLE_LONG_REPEAT_ROWS
.census_coded:
	endif
	move.w	d3,L_LBX(a5)
	move.w	d5,L_LDI(a5)
	st	L_PUSH(a5)
	movea.l	L_KH(a5),a1
	move.w	d1,d3			; BX: the line's length
.kl:	tst.w	d3			; 1B58:0131
	beq	.kd
	moveq	#0,d1
	GETB	d1
	lsr.w	#1,d1
	bcc.s	.kt
	cmp.w	d3,d1
	bhi	ctrl_fail
	sub.w	d1,d3
	GETB	d4			; a run: its byte
	move.l	d1,d5
	CENSUS_PACKET	CENSUS_REPEAT,d5
	FILL_SHORT
	bra	.kl
.kt:	cmp.w	d3,d1
	bhi	ctrl_fail
	sub.w	d1,d3
	move.l	d1,d4
	CENSUS_PACKET	CENSUS_LITERAL,d4
	COPY_SHORT
	bra	.kl
.kd:	move.w	d6,L_LSI(a5)		; 1B58:0157
	movea.l	L_KH(a5),a3
	suba.l	d2,a3			; from scratch + left clip
	ZX	d0,L_LDI(a5)
	movea.l	a2,a1
	suba.l	d0,a1
	exg	a0,a3
	ZX	d5,L_LBX(a5)
	bsr	mb
	exg	a0,a3
	moveq	#0,d1			; CX after the REPs; BX 0
	bra	.l
	; a coded line not drawn (1B58:017B)
.ks:	tst.w	d1
	beq	.l
	moveq	#0,d0
	GETB	d0
	lsr.w	#1,d0
	bcs.s	.kq
	cmp.w	d1,d0
	bhi	line_fail
	sub.w	d0,d1
	SKIP	d0
	bra	.ks
.kq:	cmp.w	d1,d0
	bhi	line_fail
	sub.w	d0,d1
	moveq	#1,d4
	SKIP	d4
	bra	.ks
	; the ends: a count 0 (OR CX,CX), a line past [bp+14h] (CMP AX,[bp+14h])
.e0:	clr.b	L_EXIT(a5)
	move.w	d3,L_BX(a5)
	move.w	d2,L_DX(a5)
	bra.s	.z
.e3:	move.b	#1,L_EXIT(a5)
	move.w	d1,L_CNT(a5)
	move.w	d2,L_Y3(a5)
	move.w	d3,L_BX(a5)
	move.w	d2,L_DX(a5)
.z:	bsr	frame_words
	; the registers at the RETF
	move.w	L_DSE(a5),G_DS(a6)
	move.w	L_ES(a5),G_ES(a6)
	movea.l	a6,a1
	suba.l	#$7fff,a1
	suba.l	L_ES16(a5),a1		; ES: its plain base
	moveq	#0,d0
	moveq	#0,d1
	tst.b	L_EXIT(a5)
	bne.s	.f3
	; OR CX,CX: ZF, PF; CF OF SF clear (AF: 0, undefined after the OR)
	move.b	#4,G_FL+1(a6)
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	bra.s	.r
.f3:	move.w	L_Y3(a5),d0		; AX: the line's y
	move.w	L_CNT(a5),d1		; CX: its count
	move.w	d0,d6
	sub.w	L_YMAX(a5),d6		; CMP AX,[bp+14h]
	move.w	ccr,d7
	and.b	#$0f,d7
	move.b	d7,G_FL+1(a6)
	move.b	d6,G_PF(a6)
	move.w	L_YMAX(a5),d7
	eor.w	d0,d7
	eor.w	d6,d7
	and.b	#$10,d7
	move.b	d7,G_AF(a6)
.r:	moveq	#0,d2
	move.w	L_DX(a5),d2
	moveq	#0,d3
	move.w	L_BX(a5),d3
	lea	LOC(a5),sp
	movem.l	16(sp),d4-d5
	movem.l	28(sp),a2-a5
	lea	SAVED(sp),sp
	moveq	#1,d7			; the resume at the RETF
	rts

; A line's check failed before it wrote (a4: its SI at its head): the first
; declines, any other continues at its head, 1B58:00AC, with the registers the
; line before leaves.
line_fail:
	cmp.l	#$10000,L_SIP(a5)
	beq	walk_decline
	move.w	L_SIP+2(a5),d6
	clr.b	L_RSTOP(a5)
	bsr	replay
	move.w	a4,L_XSI(a5)
	move.w	L_ES(a5),L_XES(a5)
	move.w	#$14,L_XSP(a5)		; ENTER's BP and locals, the three pushes
	move.w	#X_LINE,L_XD7(a5)
	bra	exit_at
; A control past its drawn line's bytes (d6: SI past it, d3 BX, d2 DX, a1 the
; scratch buffer's next byte): at the control loop's head, 1B58:0131, the
; control unread; AX from a replay of the line (a4) to that head.
ctrl_fail:
	subq.w	#1,d6
	move.w	d6,L_XSI(a5)
	move.w	d6,L_KSI(a5)
	move.w	d3,L_KBX(a5)
	move.w	d2,L_RDX(a5)
	move.l	L_KH(a5),d0
	sub.l	a1,d0
	add.w	#SCR,d0
	move.w	d0,L_RDI(a5)		; DI: SCR + the bytes decoded
	move.w	a4,d6
	st	L_RSTOP(a5)
	bsr	replay
	move.w	L_KBX(a5),L_RBX(a5)
	clr.w	L_RCX(a5)		; CX 0 after the REPs (XOR CX,CX at the first)
	move.w	#SEGD,L_XES(a5)
	move.w	#$18,L_XSP(a5)		; and the line's PUSH BX, PUSH DI
	move.w	#X_CTRL,L_XD7(a5)
; The exit at a root loop head: the stack words, then the registers (L_R*,
; L_XSI, L_XES; SP L_XSP below the entry's, BP 2 below it), d7 L_XD7.
exit_at:
	bsr	frame_words
	move.w	L_SPRDS(a5),G_DS(a6)
	move.w	L_XES(a5),G_ES(a6)
	movea.l	a6,a1
	suba.l	#$7fff,a1
	moveq	#0,d0
	move.w	L_XES(a5),d0
	lsl.l	#4,d0
	suba.l	d0,a1			; ES: its plain base
	movea.l	a6,a3
	suba.l	#$7fff,a3
	suba.l	L_DS16(a5),a3		; DS: its plain base
	move.l	LOC+16(a5),d4
	eori.w	#$7fff,d4		; the entry's SP
	move.w	d4,d5
	sub.w	L_XSP(a5),d4
	eori.w	#$7fff,d4		; SP
	subq.w	#2,d5
	eori.w	#$7fff,d5		; BP: ENTER's
	moveq	#0,d0
	move.w	L_RAX(a5),d0
	moveq	#0,d1
	move.w	L_RCX(a5),d1
	moveq	#0,d2
	move.w	L_RDX(a5),d2
	moveq	#0,d3
	move.w	L_RBX(a5),d3
	moveq	#0,d7
	move.w	L_RDI(a5),d7
	movea.w	d7,a5			; (a5 the locals' last use: d7, a4 from them)
	move.w	L_XD7(sp),d7
	movea.w	L_XSI(sp),a4
	movea.l	LOC+28(sp),a2		; SS: its base
	lea	LOC+SAVED(sp),sp
	rts

walk_decline:
	move.w	L_DSE(a5),G_DS(a6)
decline:
	lea	LOC(a5),sp
	movem.l	(sp)+,d0-d5/a1-a5
sprite_no:
	moveq	#0,d7
	rts

; The stack words below the entry's SS:SP as the original leaves them; d0 a0.
frame_words:
	movea.l	L_HS(a5),a0
	move.l	LOC+20(a5),d0
	eori.w	#$7fff,d0
	move.w	d0,1(a0)		; ENTER: BP
	move.w	L_SPRDS(a5),3(a0)	; [bp-2]
	move.w	L_LSI(a5),5(a0)		; [bp-4]
	move.w	L_ES(a5),7(a0)		; [bp-6]
	move.w	L_DI0(a5),9(a0)		; [bp-8]
	move.w	#SEGD,$b(a0)		; [bp-0Ah]
	move.w	#SCR,$d(a0)		; [bp-0Ch]
	move.w	L_DSE(a5),$f(a0)	; PUSH DS
	move.l	LOC+36(a5),d0
	move.w	d0,$11(a0)		; PUSH SI
	move.l	LOC+40(a5),d0
	move.w	d0,$13(a0)		; PUSH DI
	tst.b	L_PUSH(a5)
	bne.s	.p
	move.w	#RETW,$15(a0)		; CALL 0351h
	rts
.p:	move.w	L_LBX(a5),$15(a0)	; PUSH BX
	move.w	L_LDI(a5),$17(a0)	; PUSH DI
	rts

; The original's registers over one line from its head (d6: its SI): at its end
; (1B58:00AC next) into L_RAX L_RCX L_RDX L_RBX L_RDI, or (L_RSTOP) AX alone at
; its control loop's head where SI = L_KSI and BX = L_KBX. Reads through the
; guard as the walk does; nothing written. d0-d5 d7 a0 used.
replay:
	moveq	#0,d7
	GETW	d1,d4			; CX
	GETW	d3,d4
	add.w	L_X(a5),d3		; BX
	GETW	d2,d4
	add.w	L_Y(a5),d2		; DX
	move.w	d2,d0			; AX (1B58:00C2)
	mulu.w	L_STR(a5),d0		; MUL WORD [bp+16h]
	move.w	L_DI0(a5),d5
	add.w	d0,d5			; DI
	moveq	#0,d2			; DX
	move.w	L_XMIN(a5),d0		; AX
	cmp.w	d0,d3
	bge	.x
	sub.w	d3,d0
	move.w	d0,d2
	add.w	d0,d3
.x:	add.w	d3,d5
	lsr.w	#1,d1			; CX: the length
	bcs	.k
	move.w	L_XMAX(a5),d0		; a plain line
	sub.w	d3,d0
	blt	.out
	addq.w	#1,d0
	cmp.w	d2,d1
	ble	.out
	sub.w	d2,d1
	moveq	#0,d2
	cmp.w	d0,d1
	ble	.rc
	sub.w	d0,d1
	move.w	d1,d2
	move.w	d0,d1
.rc:	add.w	d1,d5			; DI past the copy
	moveq	#0,d1			; CX after the REPs
	bra	.out
.k:	move.w	L_XMAX(a5),d0		; a coded line
	sub.w	d3,d0
	blt	.ks
	addq.w	#1,d0
	cmp.w	d2,d1
	ble	.ks
	move.w	d1,d4			; PUSH BX: min(CX - DX, AX)
	sub.w	d2,d4
	cmp.w	d0,d4
	ble	.kb
	move.w	d0,d4
.kb:	move.w	d4,L_RVIS(a5)
	move.w	d5,L_RVDI(a5)
	move.w	d1,d3			; BX: the length
	moveq	#0,d1			; CX
.kl:	tst.b	L_RSTOP(a5)		; 1B58:0131
	beq	.kn
	cmp.w	L_KSI(a5),d6
	bne	.kn
	cmp.w	L_KBX(a5),d3
	bne	.kn
	move.w	d0,L_RAX(a5)
	rts
.kn:	tst.w	d3
	beq	.kd
	GETB	d4
	move.b	d4,d0			; AL: the control
	moveq	#0,d1
	move.b	d4,d1
	lsr.w	#1,d1
	bcc	.kt
	sub.w	d1,d3
	GETB	d4
	move.b	d4,d0			; a run: AH = AL = its byte
	lsl.w	#8,d0
	move.b	d4,d0
	moveq	#0,d1
	bra	.kl
.kt:	sub.w	d1,d3
	ZX	d4,d1
	SKIP	d4
	moveq	#0,d1
	bra	.kl
.kd:	move.w	L_RVIS(a5),d1		; 1B58:0157: POP DI, POP CX, the copy
	move.w	d1,d4
	asr.w	#1,d4
	add.w	d4,d4
	and.w	#1,d1
	add.w	d1,d4
	move.w	L_RVDI(a5),d5
	add.w	d4,d5
	moveq	#0,d1
	bra	.out
.ks:	moveq	#0,d0			; not drawn (1B58:017B): XOR AX,AX
.kq:	tst.w	d1
	beq	.out
	GETB	d4
	moveq	#0,d0
	move.b	d4,d0
	lsr.w	#1,d0			; AX: the control >> 1
	bcs	.kr
	sub.w	d0,d1
	ZX	d4,d0
	SKIP	d4
	bra	.kq
.kr:	sub.w	d0,d1
	moveq	#1,d4
	SKIP	d4
	bra	.kq
.out:	move.w	d0,L_RAX(a5)
	move.w	d1,L_RCX(a5)
	move.w	d2,L_RDX(a5)
	move.w	d3,L_RBX(a5)
	move.w	d5,L_RDI(a5)
	rts


; rt_hle_sprite_draw: FRONTEND 1B58:000D (FRONTEND.OVL+1746D), the sprite draw
; its callers take when the sprite lies wholly inside the clip (12A8:0102,
; 12A8:0248), to its RETF at 1B58:0079 (+174D9): the sprite's lines (the format
; above) drawn unclipped to the destination (the far pointer 3A07:5DAA) at
; (y + [bp+0Ch]) * [bp+0Eh] + x + [bp+0Ah], a coded line decoded straight to it.
;
; Here: the same walk in the original's order, the sprite through the EMS guard
; (rt_ems_ds) one frame page at a time; each line's destination span checked
; before it writes. A span past its window (offset past FFFFh or past A0000h)
; continues in generated code at the line loop's head 1B58:0022 (+17482, d7 2)
; with the registers the line before it left (the first line included: the
; original reaches the head from the PUSH DI before it), a control past the
; bytes its line has left at the control loop's head 1B58:004C (+174AC, d7 3),
; the control unread. At either head the stack words are the original's and its
; next instruction sets the flags. At the end the stack words (ENTER's BP, the
; pushes of DS, SI, DI and the destination's offset), and the registers and flags
; the original leaves at the RETF (d7 1). Declined before any guard or write: DF
; or TF set, SP below 0Ah or above FFF0h, the stack at 9FFF0h or above, the
; destination's segment at A000h or above or its window meeting the driver's
; DS's (the IRQ0 footprint's class G, the row's excludes) or the stack words and
; arguments, a source segment below D001h whose window meets the destination's
; or the stack.

X_DLINE	equ	2			; d7: 1B58:0022, the line loop's head (+17482)
X_DCTRL	equ	3			; d7: 1B58:004C, the control loop's head (+174AC)
; a destination span at offset \1.w of \2.l bytes: past D_OLIM, at the line's head
DSPAN	macro
	ZX	d0,\1
	add.l	\2,d0
	cmp.l	D_OLIM(a5),d0
	bhi	draw_line_fail
	endm

D_HS	equ	0			; TOP - the entry's linear SS:SP
D_S	equ	4			; the entry's linear SS:SP
;	equ	8			; L_DS16: the sprite's segment * 16 (refill)
D_ES16	equ	12			; the destination's segment * 16
D_OLIM	equ	16			; a destination span's end, at most (offset)
D_X	equ	20			; the arguments
D_Y	equ	22
D_STR	equ	24
D_SPRSI	equ	26
D_ES	equ	28			; the destination
D_DI0	equ	30
D_DSE	equ	32			; DS at the entry
D_AX	equ	34			; AX
D_HAX	equ	36			; the registers at the line's head
D_HCX	equ	38
D_HDX	equ	40
D_HBX	equ	42
D_HDI	equ	44
D_HSI	equ	46
;	equ	48			; L_SPRDS: the sprite's segment (refill)
D_RAX	equ	50			; an exit's registers
D_RCX	equ	52
D_RDX	equ	54
D_RBX	equ	56
D_RDI	equ	58
D_RSI	equ	60
D_XD7	equ	62

rt_hle_sprite_draw:
	CENSUS_SCOPE	1
	tst.b	G_DF(a6)
	bne	sprite_no
	tst.b	G_TF(a6)
	bne	sprite_no
	movem.l	d0-d5/a1-a5,-(sp)
	lea	-LOC(sp),sp
	movea.l	sp,a5
	moveq	#0,d7
	move.w	G_SS(a6),d7
	lsl.l	#4,d7
	moveq	#0,d6
	move.w	d4,d6
	eori.w	#$7fff,d6		; SP
	cmp.l	#$a,d6
	bcs	decline
	cmp.l	#$fff0,d6
	bhi	decline
	add.l	d6,d7
	cmp.l	#$9fff0,d7
	bcc	decline
	move.l	d7,D_S(a5)
	movea.l	a6,a0
	suba.l	d7,a0
	move.l	a0,D_HS(a5)
	move.w	-5(a0),D_SPRSI(a5)	; [bp+6]
	move.w	-7(a0),L_SPRDS(a5)
	move.w	-9(a0),D_X(a5)		; [bp+0Ah]
	move.w	-$b(a0),D_Y(a5)
	move.w	-$d(a0),D_STR(a5)	; [bp+0Eh]
	movea.l	a6,a0
	suba.l	#PTR,a0
	move.w	-1(a0),D_DI0(a5)
	move.w	-3(a0),D_ES(a5)
	move.w	G_DS(a6),D_DSE(a5)
	moveq	#0,d0
	move.w	L_SPRDS(a5),d0
	lsl.l	#4,d0
	move.l	d0,L_DS16(a5)
	; the destination's window [d0, d1)
	moveq	#0,d0
	move.w	D_ES(a5),d0
	lsl.l	#4,d0
	move.l	d0,D_ES16(a5)
	move.l	#$a0000,d1
	sub.l	d0,d1
	bls	decline
	cmp.l	#$10000,d1
	bls.s	.ol
	move.l	#$10000,d1
.ol:	move.l	d1,D_OLIM(a5)
	add.l	d0,d1
	movea.l	a6,a0			; the driver's DS (class G): its window
	suba.l	#DRV_DS_SLOT,a0
	moveq	#0,d2
	move.w	-1(a0),d2
	lsl.l	#4,d2
	move.l	d2,d3
	add.l	#$10000,d3
	APART	d0,d1,d2,d3
	move.l	D_S(a5),d2
	sub.l	#$a,d2
	move.l	d2,d3
	add.l	#$1a,d3
	APART	d0,d1,d2,d3		; the stack words and arguments
	; a source window below D001h: apart from the stack (d2, d3) and the destination
	cmp.w	#$d001,L_SPRDS(a5)
	bcc.s	.ems
	move.l	L_DS16(a5),d0		; its whole window: SI wraps at FFFFh
	move.l	d0,d1
	add.l	#$10000,d1
	APART	d0,d1,d2,d3
	move.l	D_ES16(a5),d2
	move.l	d2,d3
	add.l	D_OLIM(a5),d3
	APART	d0,d1,d2,d3
.ems:	move.w	L_SPRDS(a5),G_DS(a6)	; the guard's segment
	movem.l	LOC+4(a5),d1-d3		; CX DX BX at the entry
	lea	1(a6),a4
	suba.l	D_ES16(a5),a4		; destination origin for all the rows
	move.w	#SEGD,D_AX(a5)		; MOV AX,3A07h (relocated)
	move.w	D_DI0(a5),d5		; DI: the destination's offset
	move.w	D_SPRSI(a5),d6
	moveq	#0,d7			; the first read takes a chunk
	; The walk. d1 CX, d2 DX, d3 BX, d5 DI, d6 SI; d0 d4 a1 scratch.
	; 1B58:0022: the next line
.l:	move.w	D_AX(a5),D_HAX(a5)
	move.w	d1,D_HCX(a5)
	move.w	d2,D_HDX(a5)
	move.w	d3,D_HBX(a5)
	move.w	d5,D_HDI(a5)
	move.w	d6,D_HSI(a5)
	HEADER	d1,d3,d4,d0,.end
	add.w	D_X(a5),d3		; BX
	add.w	D_Y(a5),d4
	mulu.w	D_STR(a5),d4		; MUL WORD [bp+0Eh]: DX:AX
	move.w	d4,D_AX(a5)
	move.l	d4,d2
	swap	d2			; DX
	move.w	D_DI0(a5),d5
	add.w	d4,d5
	add.w	d3,d5			; DI
	lsr.w	#1,d1
	bcs.s	.k
	; a plain line: CX >> 1 bytes copied
	ZX	d4,d1
	DSPAN	d5,d4
	ZX	d0,d5
	movea.l	a4,a1
	suba.l	d0,a1
	move.w	d5,d1
	add.w	d4,d1			; DI past the copy
	CENSUS_INC	CENSUS_PLAIN_ROWS
	CENSUS_ADD	CENSUS_PLAIN_PIXELS,d4
	COPY_SHORT
	move.w	d1,d5
	moveq	#0,d1			; CX after the REPs
	bra	.l
	; a coded line (1B58:003D): BX its length
.k:	move.w	d1,d3
	beq	.l
	ZX	d4,d1
	DSPAN	d5,d4
	CENSUS_INC	CENSUS_CODED_ROWS
	CENSUS_ADD	CENSUS_CODED_PIXELS,d4
	ZX	d0,d5
	movea.l	a4,a1
	suba.l	d0,a1
.kl:	tst.w	d3			; 1B58:004C
	beq	.kd
	GETB	d4
	moveq	#0,d0
	move.b	d4,d0
	lsr.w	#1,d0
	bcs.s	.kr
	cmp.w	d3,d0			; a literal
	bhi	draw_ctrl_fail
	move.b	d4,D_AX+1(a5)		; AL: the control
	sub.w	d0,d3
	move.l	d0,d4
	CENSUS_PACKET	CENSUS_LITERAL,d4
	COPY_SHORT
	moveq	#0,d1
	bra.s	.kl
.kr:	cmp.w	d3,d0			; a run
	bhi	draw_ctrl_fail
	sub.w	d0,d3
	move.l	d0,d5
	GETB	d4			; its byte: AL and AH
	move.b	d4,D_AX(a5)
	move.b	d4,D_AX+1(a5)
	CENSUS_PACKET	CENSUS_REPEAT,d5
	FILL_SHORT
	moveq	#0,d1
	bra	.kl
.kd:	move.l	a6,d5			; DI from the destination's host pointer
	sub.l	a1,d5
	addq.l	#1,d5
	sub.l	D_ES16(a5),d5
	bra	.l
	; the end: a count 0 (OR AX,AX)
.end:	move.w	D_HCX(a5),d1		; the terminator only changes AX
	bsr	draw_frame
	move.w	D_DSE(a5),G_DS(a6)
	move.w	D_ES(a5),G_ES(a6)
	movea.l	a6,a1
	suba.l	#$7fff,a1
	suba.l	D_ES16(a5),a1		; ES: its plain base
	move.b	#4,G_FL+1(a6)		; ZF, PF; CF OF SF clear (AF 0)
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	moveq	#0,d0			; AX
	and.l	#$ffff,d1		; CX
	and.l	#$ffff,d2		; DX
	and.l	#$ffff,d3		; BX
	lea	LOC(a5),sp
	movem.l	16(sp),d4-d5
	movem.l	28(sp),a2-a5
	lea	SAVED(sp),sp
	moveq	#1,d7			; the resume at the RETF
	rts

; A line's span past its window, before it wrote: at its head, 1B58:0022, the
; registers the line before left.
draw_line_fail:
	move.w	D_HAX(a5),D_RAX(a5)
	move.w	D_HCX(a5),D_RCX(a5)
	move.w	D_HDX(a5),D_RDX(a5)
	move.w	D_HBX(a5),D_RBX(a5)
	move.w	D_HDI(a5),D_RDI(a5)
	move.w	D_HSI(a5),D_RSI(a5)
	move.w	#X_DLINE,D_XD7(a5)
	bra.s	draw_exit
; A control past its line's bytes (d6 SI past it, d1 CX, d2 DX, d3 BX, a1 DI's
; host pointer): at the control loop's head, 1B58:004C, the control unread.
draw_ctrl_fail:
	subq.w	#1,d6
	move.w	d6,D_RSI(a5)
	move.w	D_AX(a5),D_RAX(a5)
	move.w	d1,D_RCX(a5)
	move.w	d2,D_RDX(a5)
	move.w	d3,D_RBX(a5)
	move.l	a6,d0
	sub.l	a1,d0
	addq.l	#1,d0
	sub.l	D_ES16(a5),d0
	move.w	d0,D_RDI(a5)
	move.w	#X_DCTRL,D_XD7(a5)
; The exit at a loop head: the stack words, then the registers (D_R*; DS the
; sprite's, ES the destination's, SP 0Ah below the entry's, BP 2 below it).
draw_exit:
	bsr	draw_frame
	move.w	L_SPRDS(a5),G_DS(a6)
	move.w	D_ES(a5),G_ES(a6)
	movea.l	a6,a1
	suba.l	#$7fff,a1
	suba.l	D_ES16(a5),a1		; ES: its plain base
	movea.l	a6,a3
	suba.l	#$7fff,a3
	suba.l	L_DS16(a5),a3		; DS: its plain base
	move.l	LOC+16(a5),d4
	eori.w	#$7fff,d4		; the entry's SP
	move.w	d4,d5
	sub.w	#$a,d4
	eori.w	#$7fff,d4		; SP
	subq.w	#2,d5
	eori.w	#$7fff,d5		; BP: ENTER's
	moveq	#0,d0
	move.w	D_RAX(a5),d0
	moveq	#0,d1
	move.w	D_RCX(a5),d1
	moveq	#0,d2
	move.w	D_RDX(a5),d2
	moveq	#0,d3
	move.w	D_RBX(a5),d3
	moveq	#0,d7
	move.w	D_RDI(a5),d7
	movea.l	d7,a0
	move.w	D_XD7(a5),d7
	movea.w	D_RSI(a5),a4
	movea.l	LOC+28(a5),a2		; SS: its base
	movea.l	a0,a5			; DI (a5 the locals' last use)
	lea	LOC+SAVED(sp),sp
	rts

; The stack words below the entry's SS:SP as the original leaves them; d0 a0.
draw_frame:
	movea.l	D_HS(a5),a0
	move.l	LOC+20(a5),d0
	eori.w	#$7fff,d0
	move.w	d0,1(a0)		; ENTER: BP
	move.w	D_DSE(a5),3(a0)		; PUSH DS
	move.l	LOC+36(a5),d0
	move.w	d0,5(a0)		; PUSH SI
	move.l	LOC+40(a5),d0
	move.w	d0,7(a0)		; PUSH DI
	move.w	D_DI0(a5),9(a0)		; PUSH DI: the destination's offset
	rts

; rt_hle_zoom_draw: FRONTEND 1A9F:0172 (FRONTEND.OVL+16A42), the bitmap zoomer's
; draw, to its RETF at 1A9F:0186 (+16A56). The zoomer (1A9F:0000) has built its
; tables in its code segment: per source column a byte count (CS:0274h) and a word
; offset (CS:047Ch), per source row a byte count (CS:03B4h) and a word offset
; (CS:06FCh). The sprite (the far pointer at [bp+6], the decoder's line format,
; x and y source indices) is drawn to the destination (the far pointer
; 3A07:5DAA): each line at the low byte of the row's offset plus [bp+0Ch], times
; 320, plus the column's offset and [bp+0Ah], once per its row's count (0: the
; line skipped by 1A9F:024B), each time 320 bytes on, each source pixel stored as
; many times as its column's count (the count, and the high byte of the pixels
; left: the REP's CX), a coded line's controls as in the decoder.
;
; Here: the same in the original's order, the sprite through the EMS guard
; (rt_ems_ds) one frame page at a time, re-read for each repeat as the original
; re-reads it, the stack words the original pushes left as it leaves them. Each
; line is checked before its first write (its own pushes included): its table
; reads within CS:0274h-088Bh, a control of no pixels or past the pixels its line
; has left, and its destination extent (its repeats' spans) past its window
; (offset past FFFFh, or past A0000h) continue in generated code at the line
; loop's head 1A9F:017A (+16A4A, d7 2) with the registers the line before it left
; (the first line included). At the end the registers and flags the original
; leaves at the RETF (d7 1). Declined before any guard or write: DF or TF set,
; DS not DGROUP, SP not BP - 8, BP below 16h or above FFF0h, the stack at 9FFF0h
; or above, the tables at A0000h or above, the destination's segment at A000h or
; above or its window meeting the driver's DS's (class G, kept apart as the
; decoder keeps it), the tables or the stack words, a source segment below D001h
; whose window meets the destination's or the stack.

X_ZLINE	equ	2			; d7: 1A9F:017A, the line loop's head (+16A4A)

Z_HB	equ	0			; TOP - SS:BP
Z_CSH	equ	4			; TOP - CS * 16 + 1 (the byte at CS:x: Z_CSH - x - 1)
;	equ	8			; L_DS16: the sprite's segment * 16 (refill)
Z_ES16	equ	12			; the destination's segment * 16
Z_OLIM	equ	16			; a destination extent's end, at most (offset)
Z_X	equ	20			; [bp+0Ah]
Z_Y	equ	22			; [bp+0Ch]
Z_ES	equ	24			; the destination
Z_DI0	equ	26
Z_AX	equ	28			; AX
Z_HAX	equ	30			; the registers at the line's head
Z_HCX	equ	32
Z_HDX	equ	34
Z_HBX	equ	36
Z_HDI	equ	38
Z_HSI	equ	40
Z_CNT	equ	42			; the line: its count word (CX)
Z_LX	equ	44			; its x and y words
Z_LY	equ	46
;	equ	48			; L_SPRDS: the sprite's segment (refill)
Z_LDI	equ	50			; its first repeat's DI
Z_LSI	equ	52			; SI past its header (DX)
Z_REP	equ	54			; its repeats (AL)
Z_AH	equ	56			; AX after its offsets
Z_CSW	equ	58			; CS (the far call's push)
Z_BP	equ	60			; BP
Z_K	equ	62			; the repeats left
Z_SRC	equ	64			; [bp+6]
Z_DIK	equ	66			; this repeat's DI
Z_LINE_SRC equ	68			; mapped host pointer at the line's start
Z_LINE_ROOM equ	72			; bytes left in its source window
Z_COL_PTR equ	76			; this line's first column count
Z_LINE_BYTES equ	80			; checked bytes consumed by the line

; \1.w = the table word at CS:\2.w (\2 a data register, zero-extended here; a1)
TABW	macro
	and.l	#$ffff,\2
	movea.l	Z_CSH(a5),a1
	suba.l	\2,a1
	move.w	-(a1),\1
	endm
; \2 = the pre-decrement pointer to the table byte at CS:\1.w (\1 a data register,
; zero-extended here)
TABP	macro
	and.l	#$ffff,\1
	movea.l	Z_CSH(a5),\2
	suba.l	\1,\2
	endm

rt_hle_zoom_draw:
	CENSUS_SCOPE	2
	tst.b	G_DF(a6)
	bne	sprite_no
	tst.b	G_TF(a6)
	bne	sprite_no
	cmp.w	#SEGD,G_DS(a6)
	bne	sprite_no
	movem.l	d0-d5/a1-a5,-(sp)
	lea	-LOC(sp),sp
	movea.l	sp,a5
	move.w	d6,Z_CSW(a5)
	and.l	#$ffff,d6
	lsl.l	#4,d6			; CS * 16
	move.l	d6,d0
	add.l	#$88c,d0
	cmp.l	#$a0000,d0
	bhi	decline
	movea.l	a6,a0
	suba.l	d6,a0
	addq.l	#1,a0
	move.l	a0,Z_CSH(a5)
	moveq	#0,d0
	move.w	d5,d0
	eori.w	#$7fff,d0		; BP
	move.w	d0,Z_BP(a5)
	move.w	d4,d1
	eori.w	#$7fff,d1		; SP
	addq.w	#8,d1
	cmp.w	d0,d1
	bne	decline
	cmp.l	#$16,d0
	bcs	decline
	cmp.l	#$fff0,d0
	bhi	decline
	moveq	#0,d7
	move.w	G_SS(a6),d7
	lsl.l	#4,d7
	add.l	d0,d7			; SS:BP
	cmp.l	#$9fff0,d7
	bcc	decline
	movea.l	a6,a0
	suba.l	d7,a0
	move.l	a0,Z_HB(a5)
	move.w	-7(a0),Z_SRC(a5)	; [bp+6]
	move.w	-9(a0),L_SPRDS(a5)
	move.w	-$b(a0),Z_X(a5)		; [bp+0Ah]
	move.w	-$d(a0),Z_Y(a5)
	movea.l	a6,a0
	suba.l	#PTR,a0
	move.w	-1(a0),Z_DI0(a5)
	move.w	-3(a0),Z_ES(a5)
	moveq	#0,d0
	move.w	L_SPRDS(a5),d0
	lsl.l	#4,d0
	move.l	d0,L_DS16(a5)
	; the destination's window [d0, d1)
	moveq	#0,d0
	move.w	Z_ES(a5),d0
	lsl.l	#4,d0
	move.l	d0,Z_ES16(a5)
	move.l	#$a0000,d1
	sub.l	d0,d1
	bls	decline
	cmp.l	#$10000,d1
	bls.s	.ol
	move.l	#$10000,d1
.ol:	move.l	d1,Z_OLIM(a5)
	add.l	d0,d1
	movea.l	a6,a0			; the driver's DS (class G): its window
	suba.l	#DRV_DS_SLOT,a0
	moveq	#0,d2
	move.w	-1(a0),d2
	lsl.l	#4,d2
	move.l	d2,d3
	add.l	#$10000,d3
	APART	d0,d1,d2,d3
	move.l	d6,d2			; the tables
	add.l	#$274,d2
	move.l	d6,d3
	add.l	#$88c,d3
	APART	d0,d1,d2,d3
	move.l	d7,d2			; the stack words: [SS:BP - 16h, SS:BP + 10h)
	sub.l	#$16,d2
	move.l	d7,d3
	add.l	#$10,d3
	APART	d0,d1,d2,d3
	; a source window below D001h: apart from the stack (d2, d3) and the destination
	cmp.w	#$d001,L_SPRDS(a5)
	bcc.s	.ems
	move.l	L_DS16(a5),d0
	move.l	d0,d1
	add.l	#$10000,d1
	APART	d0,d1,d2,d3
	move.l	Z_ES16(a5),d2
	move.l	d2,d3
	add.l	Z_OLIM(a5),d3
	APART	d0,d1,d2,d3
.ems:	move.w	L_SPRDS(a5),G_DS(a6)	; LDS: the guard's segment
	movem.l	LOC(a5),d0-d3		; AX CX DX BX at the entry
	move.w	d0,Z_AX(a5)
	move.w	Z_DI0(a5),d5		; LES DI
	movea.l	Z_HB(a5),a2
	move.w	d5,9(a2)		; PUSH DI
	move.w	Z_SRC(a5),d6		; SI
	moveq	#0,d7			; the first read takes a chunk
	; The walk. d1 CX, d2 DX, d3 BX, d5 DI, d6 SI at a line's head; a2 TOP - SS:BP.
	; 1A9F:017A: the next line
.l:	move.w	Z_AX(a5),Z_HAX(a5)
	move.w	d1,Z_HCX(a5)
	move.w	d2,Z_HDX(a5)
	move.w	d3,Z_HBX(a5)
	move.w	d5,Z_HDI(a5)
	move.w	d6,Z_HSI(a5)
	GETW	d4,d0			; AX: the count
	move.w	d4,Z_AX(a5)
	beq	.end
	move.w	d4,Z_CNT(a5)
	GETW	d4,d0
	move.w	d4,Z_LX(a5)		; DX: x
	GETW	d4,d0
	move.w	d4,Z_LY(a5)		; BX: y
	move.w	d6,Z_LSI(a5)
	cmp.w	#199,d4			; its table reads in CS:0274h-088Bh
	bhi	zoom_fail
	cmp.w	#519,Z_LX(a5)
	bhi	zoom_fail
	; DI: the low byte of the row's offset plus [bp+0Ch], times 320, the column's
	; offset, [bp+0Ah]
	move.w	d4,d3
	add.w	d3,d3
	add.w	#$6fc,d3
	TABW	d4,d3
	add.w	Z_Y(a5),d4
	lsl.w	#8,d4
	move.w	Z_DI0(a5),d5
	add.w	d4,d5
	lsr.w	#2,d4
	add.w	d4,d5
	move.w	Z_LX(a5),d3
	add.w	d3,d3
	move.w	d3,Z_AH(a5)		; AX: MOV AX,DX; SHL AX,1
	add.w	#$47c,d3
	TABW	d4,d3
	add.w	d4,d5
	add.w	Z_X(a5),d5
	move.w	d5,Z_LDI(a5)		; DI
	move.w	Z_LY(a5),d3
	add.w	#$3b4,d3
	TABP	d3,a1
	moveq	#0,d4
	move.b	-(a1),d4		; AL: the row's count
	move.w	d4,Z_REP(a5)
	beq	.skip
	; the line's checks: its columns, its controls, its extent
	move.w	Z_CNT(a5),d1
	lsr.w	#1,d1			; CX: its pixels
	scs	d0
	move.b	d0,-(sp)
	moveq	#0,d0
	move.w	Z_LX(a5),d0
	add.l	#$274,d0
	moveq	#0,d4
	move.w	d1,d4
	add.l	d4,d0
	cmp.l	#$88c,d0
	bhi.s	.ff
	move.l	a0,Z_LINE_SRC(a5)
	move.l	d7,Z_LINE_ROOM(a5)
	bpl.s	.window
	clr.l	Z_LINE_ROOM(a5)
.window:
	move.w	Z_LX(a5),d0
	add.w	#$274,d0
	TABP	d0,a1
	moveq	#0,d3			; the span
	tst.b	(sp)+
	bne.s	.vk
	move.w	d1,Z_LINE_BYTES(a5)
	move.w	d1,d4			; a plain line: CX, then each pixel's REP count
.vp:	moveq	#0,d0
	move.b	-(a1),d0
	beq.s	.vz
	move.w	d4,d2
	and.w	#$ff00,d2
	or.w	d2,d0
	add.l	d0,d3
.vz:	subq.w	#1,d4
	bne.s	.vp
	bra.s	.vx
.ff:	addq.l	#2,sp
	bra	zoom_fail
.vk:	move.w	d1,d2			; a coded line: DX its pixels left
.vc:	tst.w	d2
	beq.s	.vbytes
	GETB	d4
	moveq	#0,d0
	move.b	d4,d0
	lsr.w	#1,d0
	bcs.s	.vr
	beq	zoom_fail		; a literal: no pixels (its LOOP from 0), or past its line
	cmp.w	d2,d0
	bhi	zoom_fail
	sub.w	d0,d2
	move.l	d0,d5
	bsr	zsum
	SKIP	d5
	bra.s	.vc
.vr:	beq	zoom_fail		; a run
	cmp.w	d2,d0
	bhi	zoom_fail
	sub.w	d0,d2
	move.l	d0,d5
	bsr	zsum
	moveq	#1,d4
	SKIP	d4
	bra.s	.vc
.vbytes:
	move.w	d6,d0
	sub.w	Z_LSI(a5),d0
	move.w	d0,Z_LINE_BYTES(a5)
.vx:	move.w	Z_REP(a5),d0		; the extent: 320 * (repeats - 1) + the span
	subq.w	#1,d0
	mulu.w	#320,d0
	add.l	d3,d0
	ZX	d4,Z_LDI(a5)
	add.l	d4,d0
	cmp.l	Z_OLIM(a5),d0
	bhi	zoom_fail
	ZX	d0,Z_LINE_BYTES(a5)
	cmp.l	Z_LINE_ROOM(a5),d0
	bls	.contiguous
	; drawn: PUSH SI, PUSH AX (AL the repeats), then per repeat
	move.w	Z_AH(a5),d0
	move.b	Z_REP+1(a5),d0
	move.w	d0,11(a2)
	move.b	Z_REP+1(a5),Z_K(a5)
	move.w	Z_LDI(a5),Z_DIK(a5)
.rp:	subq.b	#1,Z_K(a5)		; DEC AL; PUSH AX, DI, BX, CX, DX
	move.w	Z_AH(a5),d0
	move.b	Z_K(a5),d0
	move.w	d0,11(a2)
	move.w	Z_DIK(a5),13(a2)
	move.w	Z_LX(a5),d0
	add.w	#$274,d0
	move.w	d0,15(a2)
	move.w	Z_CNT(a5),17(a2)
	move.w	Z_LSI(a5),19(a2)
	move.w	Z_LSI(a5),d6		; MOV SI,DX: the line again
	moveq	#0,d7
	TABP	d0,a4			; the column counts
	ZX	d0,Z_DIK(a5)
	add.l	Z_ES16(a5),d0
	movea.l	a6,a1
	suba.l	d0,a1
	addq.l	#1,a1			; the destination
	move.w	Z_CNT(a5),d1
	lsr.w	#1,d1
	bcs.s	.k
	move.w	d1,d2			; a plain line (1A9F:01F7)
.pp:	moveq	#0,d3
	move.b	-(a4),d3
	beq.s	.pz
	GETB	d4
	move.w	d2,d0
	and.w	#$ff00,d0
	or.w	d3,d0
	subq.w	#1,d0
.pf:	move.b	d4,-(a1)
	dbra	d0,.pf
	subq.w	#1,d2
	bne.s	.pp
	bra.s	.pe
.pz:	moveq	#1,d0
	SKIP	d0
	subq.w	#1,d2
	bne.s	.pp
.pe:	move.w	#1,21(a2)		; the last PUSH CX
	bra	.re
.k:	move.w	d1,d2			; a coded line (1A9F:020C): DX its pixels left
.kc:	tst.w	d2
	beq	.re
	GETB	d4
	moveq	#0,d0
	move.b	d4,d0
	lsr.w	#1,d0
	bcs.s	.kr
	sub.w	d0,d2			; a literal
	move.w	d0,d5
.kl:	moveq	#0,d3
	move.b	-(a4),d3
	beq.s	.kz
	GETB	d4
	subq.w	#1,d3
.kf:	move.b	d4,-(a1)
	dbra	d3,.kf
	bra.s	.kn
.kz:	moveq	#1,d0
	SKIP	d0
.kn:	subq.w	#1,d5
	bne.s	.kl
	move.w	#1,21(a2)
	bra.s	.kc
.kr:	sub.w	d0,d2			; a run
	move.w	d0,d5
	GETB	d4
.kq:	moveq	#0,d3
	move.b	-(a4),d3
	beq.s	.kw
	subq.w	#1,d3
.kg:	move.b	d4,-(a1)
	dbra	d3,.kg
.kw:	subq.w	#1,d5
	bne.s	.kq
	move.w	#1,21(a2)
	bra	.kc
.re:	add.w	#320,Z_DIK(a5)		; POP DX, CX, BX, DI; ADD DI,140h
	tst.b	Z_K(a5)
	bne	.rp
.line_done:
	; the line's end (1A9F:01D6, AL 0): the registers its pops leave
	move.w	Z_AH(a5),d0
	clr.b	d0
	move.w	d0,Z_AX(a5)
	move.w	Z_CNT(a5),d1
	move.w	Z_LSI(a5),d2
	move.w	Z_LX(a5),d3
	add.w	#$274,d3
	move.w	Z_DIK(a5),d5
	bra	.l
	; a line its row skips: 1A9F:024B (PUSH SI, the far call, its ENTER and PUSH AX)
.skip:	move.w	Z_CNT(a5),d1
	lsr.w	#1,d1			; SHR CX,1
	bcs.s	.sk
	ZX	d4,d1
	SKIP	d4			; a plain line: ADD SI,CX
	move.w	Z_LX(a5),d2
	bra.s	.sd
.sk:	move.w	d1,d2			; a coded line: DX its pixels left
.sc:	tst.w	d2
	beq.s	.sd
	GETB	d4
	moveq	#0,d0
	move.b	d4,d0
	lsr.w	#1,d0
	bcs.s	.sr
	cmp.w	d2,d0
	bhi	zoom_fail
	sub.w	d0,d2
	SKIP	d0
	bra.s	.sc
.sr:	cmp.w	d2,d0
	bhi	zoom_fail
	sub.w	d0,d2
	moveq	#1,d4
	SKIP	d4
	bra.s	.sc
.sd:	move.w	Z_CSW(a5),11(a2)	; CALLF: CS, IP
	move.w	#$01cb,13(a2)
	move.w	Z_BP(a5),15(a2)		; ENTER: BP
	move.w	Z_AH(a5),d0
	clr.b	d0
	move.w	d0,17(a2)		; PUSH AX
	move.w	d0,Z_AX(a5)
	move.w	Z_LY(a5),d3
	add.w	#$3b4,d3
	move.w	Z_LDI(a5),d5
	bra	.l
	; the end: a count 0 (OR AX,AX), then POP DI, DI, SI, DS, LEAVE
.end:	move.w	3(a2),d0		; DS
	move.w	d0,G_DS(a6)
	and.l	#$ffff,d0
	lsl.l	#4,d0
	movea.l	a6,a3
	suba.l	#$7fff,a3
	suba.l	d0,a3			; DS: its plain base
	move.w	Z_ES(a5),G_ES(a6)
	movea.l	a6,a1
	suba.l	#$7fff,a1
	suba.l	Z_ES16(a5),a1		; ES: its plain base
	move.b	#4,G_FL+1(a6)		; ZF, PF; CF OF SF clear (AF 0)
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	moveq	#0,d0			; AX
	and.l	#$ffff,d1		; CX
	and.l	#$ffff,d2		; DX
	and.l	#$ffff,d3		; BX
	moveq	#0,d4
	move.w	Z_BP(a5),d4
	addq.w	#2,d4
	eori.w	#$7fff,d4		; SP: BP + 2
	moveq	#0,d5
	move.w	-1(a2),d5
	eori.w	#$7fff,d5		; BP: POP BP
	moveq	#0,d7
	move.w	5(a2),d7
	movea.l	d7,a4			; SI
	move.w	7(a2),d7
	movea.l	LOC+28(a5),a2		; SS: its base
	movea.l	d7,a5			; DI (a5 the locals' last use)
	lea	LOC+SAVED(sp),sp
	moveq	#1,d7			; the resume at the RETF
	rts

; Most lines fit the source window already checked during the span pass. Repeat
; those with host pointers and native counters, committing the guest stack words
; once. A line crossing a segment or EMS page uses the guarded loop above.
.contiguous:
	movea.l	Z_LINE_SRC(a5),a3
	ZX	d0,Z_LDI(a5)
	add.l	Z_ES16(a5),d0
	lea	1(a6),a2
	suba.l	d0,a2			; first repeat's destination
	ZX	d0,Z_LX(a5)
	add.w	#$274,d0
	movea.l	Z_CSH(a5),a4
	suba.l	d0,a4
	move.l	a4,Z_COL_PTR(a5)
	ZX	d7,Z_REP(a5)
.repeat:
	movea.l	a3,a0
	movea.l	a2,a1
	movea.l	Z_COL_PTR(a5),a4
	move.w	Z_CNT(a5),d2
	lsr.w	#1,d2
	bcs.s	.packet
.plain:
	moveq	#0,d3
	move.b	-(a4),d3
	beq.s	.plain_skip
	move.b	-(a0),d4
	move.w	d2,d0
	and.w	#$ff00,d0
	or.w	d0,d3
	subq.w	#1,d3
.plain_paint:
	move.b	d4,-(a1)
	dbra	d3,.plain_paint
	bra.s	.plain_next
.plain_skip:
	subq.l	#1,a0
.plain_next:
	subq.w	#1,d2
	bne.s	.plain
	bra.s	.next_repeat
.packet:
	tst.w	d2
	beq.s	.next_repeat
	moveq	#0,d5
	move.b	-(a0),d5
	lsr.w	#1,d5
	bcs.s	.run
	sub.w	d5,d2
.literal:
	moveq	#0,d3
	move.b	-(a4),d3
	beq.s	.literal_skip
	move.b	-(a0),d4
	subq.w	#1,d3
.literal_paint:
	move.b	d4,-(a1)
	dbra	d3,.literal_paint
	bra.s	.literal_next
.literal_skip:
	subq.l	#1,a0
.literal_next:
	subq.w	#1,d5
	bne.s	.literal
	bra.s	.packet
.run:
	sub.w	d5,d2
	move.b	-(a0),d4
.run_column:
	moveq	#0,d3
	move.b	-(a4),d3
	beq.s	.run_next
	subq.w	#1,d3
.run_paint:
	move.b	d4,-(a1)
	dbra	d3,.run_paint
.run_next:
	subq.w	#1,d5
	bne.s	.run_column
	bra.s	.packet
.next_repeat:
	lea	-320(a2),a2
	subq.w	#1,d7
	bne.w	.repeat
	move.l	a6,d5
	sub.l	a2,d5
	addq.l	#1,d5
	sub.l	Z_ES16(a5),d5
	move.w	d5,Z_DIK(a5)
	movea.l	Z_HB(a5),a2
	move.w	Z_AH(a5),d0
	clr.b	d0
	move.w	d0,11(a2)
	sub.w	#320,d5
	move.w	d5,13(a2)
	move.w	Z_LX(a5),d0
	add.w	#$274,d0
	move.w	d0,15(a2)
	move.w	Z_CNT(a5),17(a2)
	move.w	Z_LSI(a5),d6
	move.w	d6,19(a2)
	cmp.w	#1,Z_CNT(a5)
	beq.s	.resume
	move.w	#1,21(a2)
.resume:
	movea.l	a3,a0
	move.l	Z_LINE_ROOM(a5),d7
	ZX	d4,Z_LINE_BYTES(a5)
	SKIP	d4
	bra	.line_done

; A line's checks failed before it wrote: at its head, 1A9F:017A, the registers
; the line before left (DS the sprite's, ES the destination's, SP BP - 0Ah).
zoom_fail:
	move.w	Z_ES(a5),G_ES(a6)
	movea.l	a6,a1
	suba.l	#$7fff,a1
	suba.l	Z_ES16(a5),a1		; ES: its plain base
	movea.l	a6,a3
	suba.l	#$7fff,a3
	suba.l	L_DS16(a5),a3		; DS: its plain base
	moveq	#0,d4
	move.w	Z_BP(a5),d4
	sub.w	#$a,d4
	eori.w	#$7fff,d4		; SP
	move.l	LOC+20(a5),d5		; BP
	moveq	#0,d0
	move.w	Z_HAX(a5),d0
	moveq	#0,d1
	move.w	Z_HCX(a5),d1
	moveq	#0,d2
	move.w	Z_HDX(a5),d2
	moveq	#0,d3
	move.w	Z_HBX(a5),d3
	moveq	#0,d7
	move.w	Z_HSI(a5),d7
	movea.l	d7,a4
	move.w	Z_HDI(a5),d7
	movea.l	LOC+28(a5),a2		; SS: its base
	movea.l	d7,a5			; DI (a5 the locals' last use)
	lea	LOC+SAVED(sp),sp
	moveq	#X_ZLINE,d7
	rts

; d3.l + the d5.w column counts from -(a1) (a1 on); d0 d4 used
zsum:	move.w	d5,d4
	beq.s	.e
	subq.w	#1,d4
.l:	moveq	#0,d0
	move.b	-(a1),d0
	add.l	d0,d3
	dbra	d4,.l
.e:	rts


; FRONTEND +17436..+1743B. The caller has decoded and clipped a row and
; already selected its Y coordinate. Read the contiguous scratch span forward
; and write the destination backward. A zero byte in a span is a pixel. Gaps
; between spans belong to the guest's row headers.
MIRROR_APART	macro
	cmp.l	\2,d2
	bcc.s	.apart\@
	cmp.l	d3,\1
	bcs	\3
.apart\@:
	endm

rt_hle_mirror_span:
	tst.b	G_DF(a6)
	bne	mirror_no
	tst.b	G_TF(a6)
	bne	mirror_no
	cmp.w	#SEGD,G_DS(a6)
	bne	mirror_no
	movem.l	d2-d5/a1,-(sp)
	move.l	d6,d4
	lsl.l	#4,d4
	add.l	#$d2,d4			; original routine's first byte
	ZX	d5,d1
	beq	mirror_decline
	moveq	#0,d7
	move.w	a4,d7
	cmp.l	#SCR,d7
	bcs	mirror_decline
	move.l	d7,d6
	add.l	d5,d7
	cmp.l	#SCR+320,d7
	bhi	mirror_decline
	lea	1-SEGD*16(a6),a0
	suba.l	d6,a0
	moveq	#0,d2
	move.w	a5,d2
	addq.l	#1,d2
	move.l	d2,d3
	sub.l	d5,d2
	bcs	mirror_decline
	ZX	d6,G_ES(a6)
	lsl.l	#4,d6
	add.l	d6,d2
	add.l	d6,d3
	cmp.l	#$10000,d2
	bcs	mirror_decline
	cmp.l	#$a0000,d3
	bhi	mirror_decline
	move.l	#SEGD*16+SCR,d6
	move.l	#SEGD*16+SCR+320,d7
	MIRROR_APART	d6,d7,mirror_decline
	move.l	d4,d6
	move.l	d6,d7
	add.l	#$159,d7
	MIRROR_APART	d6,d7,mirror_decline
	ZX	d6,G_SS(a6)
	lsl.l	#4,d6
	move.l	d6,d7
	add.l	#$10000,d7
	MIRROR_APART	d6,d7,mirror_decline
	lea	-DRV_DS_SLOT(a6),a1
	ZX	d6,-1(a1)
	lsl.l	#4,d6
	move.l	d6,d7
	add.l	#$10000,d7
	MIRROR_APART	d6,d7,mirror_decline
	cmp.l	#SEGD*16+SCR+320,d6
	bcc.s	.copy
	cmp.l	#SEGD*16+SCR,d7
	bhi	mirror_decline
.copy:
	lea	1(a6),a1
	suba.l	d3,a1
	move.l	d5,d6
	lsr.l	#2,d6
	beq.s	.tail
	subq.w	#1,d6
.longs:	move.l	-(a0),d7
	ror.w	#8,d7
	swap	d7
	ror.w	#8,d7
	move.l	d7,(a1)+
	dbra	d6,.longs
.tail:	move.l	d5,d6
	and.w	#3,d6
	beq.s	.done
	subq.w	#1,d6
.bytes:	move.b	-(a0),(a1)+
	dbra	d6,.bytes
.done:
	move.b	(a0),d0			; last LODSB
	adda.w	d5,a4
	suba.w	d5,a5
	sub.w	d5,d1
	move.w	a5,d3
	addq.w	#1,d3
	move.b	G_FL+1(a6),d6		; DEC preserves the original carry
	and.b	#1,d6
	subq.w	#1,d3
	move.w	ccr,d7
	and.b	#$e,d7
	or.b	d6,d7
	move.b	d7,G_FL+1(a6)
	move.b	d3,G_PF(a6)
	and.b	#$f,d3
	cmp.b	#$f,d3
	seq	d7
	and.b	#$10,d7
	move.b	d7,G_AF(a6)
	moveq	#1,d7
	movem.l	(sp)+,d2-d5/a1
	rts

mirror_decline:
	movem.l	(sp)+,d2-d5/a1
mirror_no:
	moveq	#0,d7
	rts

; FRONTEND +173B8..+173DE. Expand the coded row into the original scratch
; buffer. The source cursor and the page's remaining bytes share refill's
; ABI with the other sprite natives. A split or out-of-line packet goes back
; to the guest before its control is consumed.
MU_AX		equ	0
MU_START	equ	16
MU_LOC		equ	52			; includes L_DS16 and L_SPRDS

rt_hle_mirror_unpack:
	tst.b	G_DF(a6)
	bne	unpack_no
	tst.b	G_TF(a6)
	bne	unpack_no
	tst.w	d3
	beq	unpack_end
	cmp.w	#SEGD,G_ES(a6)
	bne	unpack_no
	movem.l	d0-d5/a1-a5,-(sp)
	lea	-MU_LOC(sp),sp
	movea.l	sp,a5
	move.w	d0,MU_AX(a5)
	moveq	#0,d2
	move.w	MU_LOC+42(a5),d2		; DI in the low word of saved a5
	cmp.l	#SCR,d2
	bcs	unpack_decline
	and.l	#$ffff,d3
	add.l	d2,d3
	cmp.l	#SCR+320,d3
	bhi	unpack_decline
	add.l	#SEGD*16,d2
	add.l	#SEGD*16,d3
	lea	1(a6),a1
	suba.l	d2,a1
	ZX	d6,G_SS(a6)
	lsl.l	#4,d6
	move.l	d6,d7
	add.l	#$10000,d7
	moveq	#0,d0
	move.w	d4,d0
	eori.w	#$7fff,d0
	add.l	d0,d6
	MIRROR_APART	d6,d7,unpack_decline
	lea	-DRV_DS_SLOT(a6),a0
	ZX	d6,-1(a0)
	lsl.l	#4,d6
	move.l	d6,d7
	add.l	#$10000,d7
	MIRROR_APART	d6,d7,unpack_decline
	move.l	d6,d4			; driver window for the conventional source
	move.l	d7,d5
	ZX	d0,G_DS(a6)
	move.w	d0,L_SPRDS(a5)
	lsl.l	#4,d0
	move.l	d0,L_DS16(a5)
	moveq	#0,d6
	move.w	a4,d6
	add.l	d6,d0
	cmp.l	#$e0000,d0
	bcs.s	.conventional
	cmp.l	#$f0000,d0
	bcs.s	.source
	bra	unpack_decline
.conventional:
	move.l	L_DS16(a5),d7
	add.l	#$10000,d7
	cmp.l	#$a0000,d7
	bhi	unpack_decline
	MIRROR_APART	d0,d7,unpack_decline
	cmp.l	d7,d4
	bcc.s	.source
	cmp.l	d5,d0
	bcs	unpack_decline
.source:
	move.l	MU_LOC+12(a5),d3
	and.l	#$ffff,d3
	bsr	refill
	move.l	a0,MU_START(a5)
.packet:
	tst.l	d7
	ble.s	.boundary
	moveq	#0,d0
	move.b	-1(a0),d0
	move.l	d0,d4
	lsr.l	#1,d4
	cmp.l	d3,d4
	bhi.s	.boundary
	btst	#0,d0
	bne.s	.repeat
	move.l	d4,d5
	addq.l	#1,d5
	cmp.l	d7,d5
	bhi.s	.boundary
	move.b	d0,MU_AX+1(a5)
	move.l	d4,d1
	sub.l	d4,d3
	sub.l	d5,d7
	add.w	d5,d6
	subq.l	#1,a0
	subq.l	#1,d5
	bsr	mb
	bra.s	.written
.repeat:
	cmp.l	#2,d7
	blt.s	.boundary
	move.l	d4,d1
	sub.l	d4,d3
	subq.l	#2,d7
	addq.w	#2,d6
	subq.l	#1,a0
	move.b	-(a0),d4
	move.b	d4,MU_AX(a5)
	move.b	d4,MU_AX+1(a5)
	move.l	d1,d5
	FILL_SHORT
.written:
	tst.l	d3
	bne	.packet
	moveq	#1,d7
	moveq	#0,d1			; final OR BX,BX with BX=0
	bra.s	.finish
.boundary:
	cmpa.l	MU_START(a5),a0
	beq.s	unpack_decline
	moveq	#2,d7
	and.w	#1,d1			; last ADC CX,CX after REP MOVSW/STOSW
.finish:
	move.b	d1,G_PF(a6)
	subq.b	#1,d1
	and.b	#4,d1			; ZF iff the computed byte was zero
	move.b	d1,G_FL+1(a6)
	clr.b	G_AF(a6)
	ZX	d0,MU_AX(a5)
	move.l	d0,MU_LOC(a5)
	clr.l	MU_LOC+4(a5)
	move.l	d3,MU_LOC+12(a5)
	moveq	#0,d0
	move.w	d6,d0
	move.l	d0,MU_LOC+36(a5)
	move.l	a6,d0
	sub.l	a1,d0
	addq.l	#1,d0
	sub.l	#SEGD*16,d0
	move.l	d0,MU_LOC+40(a5)
	lea	MU_LOC(sp),sp
	movem.l	(sp)+,d0-d5/a1-a5
	rts

unpack_decline:
	lea	MU_LOC(sp),sp
	movem.l	(sp)+,d0-d5/a1-a5
unpack_no:
	moveq	#0,d7
	rts

unpack_end:
	move.b	#4,G_FL+1(a6)
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	moveq	#1,d7
	rts

; a0, d7 for SI (d6): the chunk from SI to its frame page's end, the frame's
; start or its segment's end; within the frame through rt_ems_ds (G_DS the
; sprite's). d0 d1 d6 kept.
refill:
	CENSUS_INC	CENSUS_REFILLS
	movem.l	d0-d1/d6,-(sp)
	moveq	#0,d0
	move.w	d6,d0
	move.l	L_DS16(a5),d1
	add.l	d0,d1			; linear
	cmp.w	#$d001,L_SPRDS(a5)
	bcs.s	.full
	cmp.l	#$e0000,d1
	bcs.s	.below
	cmp.l	#$f0000,d1
	bcc.s	.full
	and.l	#$fffc000,d1
	add.l	#$4000,d1		; the page's end
	sub.l	L_DS16(a5),d1
	cmp.l	#$10000,d1
	bls.s	.in
	move.l	#$10000,d1
.in:	sub.l	d0,d1			; the chunk's bytes
	move.l	d1,d6
	move.l	d0,d7
	lea	-$7fff(a6),a3		; DS's plain base, as a load of DS leaves it
	suba.l	L_DS16(a5),a3
	CENSUS_INC	CENSUS_EMS_REFILLS
	jsr	rt_ems_ds		; a3: the base for these bytes (d0 d1 kept)
	move.l	d1,d7
	movea.l	a3,a0
	adda.l	#$8000,a0
	suba.l	d0,a0
	bra.s	.done
.below:	move.l	#$e0000,d1
	sub.l	L_DS16(a5),d1		; the frame's start
	bra.s	.plain
.full:	move.l	#$10000,d1
.plain:	move.l	d1,d7
	sub.l	d0,d7
	move.l	L_DS16(a5),d1
	add.l	d0,d1
	movea.l	a6,a0
	suba.l	d1,a0
	addq.l	#1,a0
.done:	movem.l	(sp)+,d0-d1/d6
	rts
; refill, the byte counted
refill1:
	bsr	refill
	subq.l	#1,d7
	rts

; d4.l bytes from DS:SI to -(a1); d0 d4 d5 used
copy:	tst.l	d4
	beq.s	.d
	cmp.l	d4,d7
	bge.s	.fits
	tst.l	d7
	bgt.s	.h
	bsr	refill
.h:	move.l	d4,d5
	cmp.l	d7,d5
	bls.s	.m
	move.l	d7,d5
.m:	sub.l	d5,d4
	sub.l	d5,d7
	add.w	d5,d6
	bsr.s	mb
	bra.s	copy
.fits:	sub.l	d4,d7
	add.w	d4,d6
	move.l	d4,d5
	bra.s	mb
.d:	rts

; d5.l bytes from -(a0) to -(a1); d0 d5 used
mb:	move.l	d5,d0
	lsr.l	#2,d0
	beq.s	.b
	subq.w	#1,d0
.l:	move.l	-(a0),-(a1)
	dbra	d0,.l
.b:	and.w	#3,d5
	beq.s	.e
	subq.w	#1,d5
.y:	move.b	-(a0),-(a1)
	dbra	d5,.y
.e:	rts

; d5.l bytes of d4.b to -(a1); d0 d4 d5 used
fill:	move.b	d4,d0
	lsl.w	#8,d0
	move.b	d4,d0
	move.w	d0,d4
	swap	d0
	move.w	d4,d0
	move.l	d5,d4
	lsr.l	#2,d4
	beq.s	.b
	subq.w	#1,d4
.l:	move.l	d0,-(a1)
	dbra	d4,.l
.b:	and.w	#3,d5
	beq.s	.e
	subq.w	#1,d5
.y:	move.b	d0,-(a1)
	dbra	d5,.y
.e:	rts
