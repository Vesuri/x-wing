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
; Here: the same walk in the original's order, in two passes over the sprite.
; The first only reads (the source through the EMS guard, rt_ems_ds, one frame
; page at a time) and declines (d7 = 0) on anything the second could not repeat
; exactly: a control past the bytes its coded line or skip has left, a coded
; line past the scratch buffer's window, a destination span or a scratch read
; past its window. The second writes the destination and the scratch buffer,
; and at the end the stack words the original leaves below its frame (ENTER's
; BP and locals, the three pushes, the call's return word or the last drawn
; coded line's PUSH BX and PUSH DI). Registers and flags as the original leaves
; them at the RETF (d7 = 1: the row's resume). Declined before any guard or
; write: DF or TF set, SP below 18h or above FFE8h, the stack at 9FFE8h or
; above, the destination's segment at A000h or above or its window (64 KiB, to
; A0000h) meeting the scratch buffer's, the driver's DS's (the word at
; DRV_DS_SLOT: the IRQ0 footprint's class G, the row's excludes, owner decision
; 2026-11-27) or the stack words and arguments, a
; source segment below D001h whose window meets the destination's, the scratch
; buffer's or the stack, the stack below the scratch buffer's start but
; reaching it. Code in the destination's window (the overlay area: FLIGHT's
; code where the frontend keeps its buffer) is written as the original writes
; it. A decline after guard calls changes no guest
; state (the guards only bring frame pages up to date).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_sprite_decode
	xref	rt_ems_ds

SEGD	equ	LOADSEG+$3a07		; DGROUP: the pointer, the scratch buffer
SCR	equ	$5dae			; the scratch buffer's offset
PTR	equ	SEGD*16+$5daa		; the destination's far pointer
RETW	equ	$00a5			; CALL 0351h's return word

SAVED	equ	44			; d0-d5/a1-a5
L_HS	equ	0			; TOP - the entry's linear SS:SP
L_S	equ	4			; the entry's linear SS:SP
L_DS16	equ	8			; the sprite's segment * 16
L_ES16	equ	12			; the destination's segment * 16
L_OLIM	equ	16			; a destination span's end, at most (offset)
L_KMAX	equ	20			; the scratch buffer's bytes from SCR
L_KH	equ	24			; TOP - SEGD:SCR + 1
L_PAD	equ	28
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
L_VIS	equ	56			; a coded line: its visible bytes (PUSH BX)
L_VDI	equ	58			; and its DI (PUSH DI)
L_LBX	equ	60			; the last drawn coded line's PUSH BX
L_LDI	equ	62			; and PUSH DI
L_LSI	equ	64			; [bp-4] as left
L_BX	equ	66			; BX and DX at the end
L_DX	equ	68
L_CNT	equ	70			; CX at an end past [bp+14h]
L_Y3	equ	72			; and its line's y
L_EXIT	equ	74			; 1: the end past [bp+14h]
L_PUSH	equ	75			; a coded line was drawn
LOC	equ	76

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
; a destination span at offset \1.w of \2.l bytes: declined past L_OLIM
DCHECK	macro
	ZX	d0,\1
	add.l	\2,d0
	cmp.l	L_OLIM(a5),d0
	bhi	walk_decline
	endm
; declined if [\1, \2) and [\3, \4) meet (data registers)
APART	macro
	cmp.l	\2,\3
	bcc.s	.a\@
	cmp.l	\4,\1
	bcs	decline
.a\@:
	endm

; The walk; \1 0: the first pass (reads, checks, the end's registers), 1: the
; second (writes). d1 CX, d2 DX, d3 BX, d5 DI; d0 d4 a1 a2 scratch.
WALK	macro
	move.w	L_SPRSI(a5),d6
	moveq	#0,d7			; the first read takes a chunk
	; 1B58:0351: the lines above [bp+10h]
.s\@:	GETW	d1,d4
	tst.w	d1
	beq	.e0\@
	GETW	d3,d4
	add.w	L_X(a5),d3
	GETW	d2,d4
	add.w	L_Y(a5),d2
	cmp.w	L_YMIN(a5),d2
	bge	.c2\@
	lsr.w	#1,d1
	bcs.s	.sc\@
	ZX	d4,d1
	SKIP	d4
	bra	.s\@
.sc\@:	tst.w	d1
	beq	.s\@
	GETB	d4
	moveq	#0,d0
	move.b	d4,d0
	lsr.w	#1,d0
	bcs.s	.sr\@
	IFEQ	\1
	cmp.w	d1,d0
	bhi	walk_decline
	ENDC
	sub.w	d0,d1
	SKIP	d0
	bra	.sc\@
.sr\@:
	IFEQ	\1
	cmp.w	d1,d0
	bhi	walk_decline
	ENDC
	sub.w	d0,d1
	moveq	#1,d4
	SKIP	d4
	bra	.sc\@
	; 1B58:00AC: the next line
.l\@:	GETW	d1,d4
	tst.w	d1
	beq	.e0\@
	GETW	d3,d4
	add.w	L_X(a5),d3
	GETW	d2,d4
	add.w	L_Y(a5),d2
.c2\@:	cmp.w	L_YMAX(a5),d2		; 1B58:00C2
	bgt	.e3\@
	move.w	d2,d5
	mulu.w	L_STR(a5),d5
	add.w	L_DI0(a5),d5		; DI
	moveq	#0,d2			; DX
	move.w	L_XMIN(a5),d0
	cmp.w	d0,d3
	bge.s	.x\@
	sub.w	d3,d0
	move.w	d0,d2
	add.w	d0,d3
.x\@:	add.w	d3,d5
	lsr.w	#1,d1
	bcs	.k\@
	; a plain line (1B58:00E3)
	move.w	L_XMAX(a5),d0
	sub.w	d3,d0
	blt	.rs\@
	addq.w	#1,d0
	cmp.w	d2,d1
	ble	.rs\@
	sub.w	d2,d1
	ZX	d4,d2
	SKIP	d4
	moveq	#0,d2
	cmp.w	d0,d1
	ble.s	.rc\@
	sub.w	d0,d1
	move.w	d1,d2
	move.w	d0,d1
.rc\@:	ZX	d4,d1
	IFEQ	\1
	DCHECK	d5,d4
	SKIP	d4
	ELSE
	ZX	d0,d5
	add.l	L_ES16(a5),d0
	movea.l	a6,a1
	suba.l	d0,a1
	addq.l	#1,a1
	bsr	copy
	ENDC
	moveq	#0,d1			; CX after the REPs
	ZX	d4,d2
	SKIP	d4
	bra	.l\@
.rs\@:	ZX	d4,d1
	SKIP	d4
	bra	.l\@
	; a coded line (1B58:010F)
.k\@:	move.w	L_XMAX(a5),d0
	sub.w	d3,d0
	blt	.ks\@
	addq.w	#1,d0
	cmp.w	d2,d1
	ble	.ks\@
	move.w	d1,d3
	sub.w	d2,d3
	cmp.w	d0,d3
	ble.s	.kb\@
	move.w	d0,d3
.kb\@:	move.w	d3,L_VIS(a5)
	move.w	d5,L_VDI(a5)
	IFNE	\1
	move.w	d3,L_LBX(a5)
	move.w	d5,L_LDI(a5)
	st	L_PUSH(a5)
	movea.l	L_KH(a5),a1
	ENDC
	move.w	d1,d3			; BX: the line's length
	IFEQ	\1
	ZX	d4,d3
	cmp.l	L_KMAX(a5),d4
	bhi	walk_decline
	ENDC
.kl\@:	tst.w	d3			; 1B58:0131
	beq	.kd\@
	GETB	d4
	moveq	#0,d1
	move.b	d4,d1
	lsr.w	#1,d1
	bcc.s	.kt\@
	IFEQ	\1
	cmp.w	d3,d1
	bhi	walk_decline
	ENDC
	sub.w	d1,d3
	GETB	d4			; a run: its byte
	IFNE	\1
	move.l	d1,d5
	bsr	fill
	ENDC
	bra	.kl\@
.kt\@:
	IFEQ	\1
	cmp.w	d3,d1
	bhi	walk_decline
	ENDC
	sub.w	d1,d3
	IFEQ	\1
	SKIP	d1
	ELSE
	move.l	d1,d4
	bsr	copy
	ENDC
	bra	.kl\@
.kd\@:					; 1B58:0157
	IFNE	\1
	move.w	d6,L_LSI(a5)
	ENDC
	move.w	L_VIS(a5),d1
	move.w	d1,d4			; bytes: 2 * (CX sar 1) + (CX & 1)
	asr.w	#1,d4
	and.l	#$ffff,d4
	add.l	d4,d4
	moveq	#1,d0
	and.w	d1,d0
	add.l	d0,d4
	move.w	#SCR,d0			; from SEGD:SCR + DX
	add.w	d2,d0
	and.l	#$ffff,d0
	IFEQ	\1
	sub.l	#SCR,d0
	bcs	walk_decline
	add.l	d4,d0
	cmp.l	L_KMAX(a5),d0
	bhi	walk_decline
	move.w	L_VDI(a5),d5
	DCHECK	d5,d4
	ELSE
	add.l	#SEGD*16,d0
	movea.l	a6,a2
	suba.l	d0,a2
	addq.l	#1,a2
	ZX	d0,L_VDI(a5)
	add.l	L_ES16(a5),d0
	movea.l	a6,a1
	suba.l	d0,a1
	addq.l	#1,a1
	exg	a0,a2
	move.l	d4,d5
	bsr	mb
	exg	a0,a2
	ENDC
	moveq	#0,d1			; CX after the REPs; BX 0
	bra	.l\@
	; a coded line not drawn (1B58:017B)
.ks\@:	tst.w	d1
	beq	.l\@
	GETB	d4
	moveq	#0,d0
	move.b	d4,d0
	lsr.w	#1,d0
	bcs.s	.kq\@
	IFEQ	\1
	cmp.w	d1,d0
	bhi	walk_decline
	ENDC
	sub.w	d0,d1
	SKIP	d0
	bra	.ks\@
.kq\@:
	IFEQ	\1
	cmp.w	d1,d0
	bhi	walk_decline
	ENDC
	sub.w	d0,d1
	moveq	#1,d4
	SKIP	d4
	bra	.ks\@
	; the ends: a count 0 (OR CX,CX), a line past [bp+14h] (CMP AX,[bp+14h])
.e0\@:
	IFEQ	\1
	clr.b	L_EXIT(a5)
	move.w	d3,L_BX(a5)
	move.w	d2,L_DX(a5)
	ENDC
	bra	.z\@
.e3\@:
	IFEQ	\1
	move.b	#1,L_EXIT(a5)
	move.w	d1,L_CNT(a5)
	move.w	d2,L_Y3(a5)
	move.w	d3,L_BX(a5)
	move.w	d2,L_DX(a5)
	ENDC
.z\@:
	endm

	section	.text,code

rt_hle_sprite_decode:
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
	WALK	0
	movem.l	LOC+8(a5),d2-d3
	clr.b	L_PUSH(a5)
	move.w	L_SPRSI(a5),L_LSI(a5)
	WALK	1
	; the stack words below the entry's SS:SP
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
	bra.s	.q
.p:	move.w	L_LBX(a5),$15(a0)	; PUSH BX
	move.w	L_LDI(a5),$17(a0)	; PUSH DI
.q:	; the registers at the RETF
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

walk_decline:
	move.w	L_DSE(a5),G_DS(a6)
decline:
	lea	LOC(a5),sp
	movem.l	(sp)+,d0-d5/a1-a5
sprite_no:
	moveq	#0,d7
	rts

; a0, d7 for SI (d6): the chunk from SI to its frame page's end, the frame's
; start or its segment's end; within the frame through rt_ems_ds (G_DS the
; sprite's). d0 d1 d6 kept.
refill:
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
