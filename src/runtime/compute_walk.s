; Native compute row (annotations/hle.csv kind compute, resume continue, with exits
; and entries; Secret Weapons of the Luftwaffe's docs/native-compute.md contract,
; tools/compute_oracle.py), on the generated state-block equates. Owner decision
; 2026-11-25 (docs/design.md, "P8 hand natives"): FLIGHT's scanline walk.
;
; rt_hle_span_walk: FLIGHT.OVL+22780..+22DD8, one scanline of FLIGHT.OVL+22541's
; span buffer, to its continuation at +22DDC (d7 = 6). The walk merges the line's
; two sorted edge lists (DS:3F1Ch.. by the word at ES:pointer, DS:39DCh.. the
; same), reads the line's run stream (DS:[2F1Ch]), keeps the surfaces' edge
; counts, depths and the active stack (DS:2F4Ch, 2FCCh, 304Ch, 324Ch, the
; objects at ES:[29C6h + 2 * surface] and ES:[2BD9h + 2 * edge]) and emits each
; finished span through +22DDF and +22E3E: the span lists at ES:[2F44h] and
; ES:[2F46h], and the pixels, a fill of the surface's colour or a copy of the
; background (segment [4F15h]) into the screen (segment [22F2h], A000h) at row
; [2F32h]. Here the same instructions in the same order, on the guest's memory
; and stack (the calls' return words and the pushes, as the original leaves
; them), the registers as the original holds them, without the generated code's
; per-instruction flags, guards and poll points.
;
; The surface resolver (+22F2C, +22F81: from the rare plane test on, the far call
; to FLIGHT.OVL+162A0, a compiled routine of its own) stays generated: its five
; call sites are the row's exits (d7 = 1 +22893, 2 +22BDB, 3 +22C43, 4 +22C95,
; 5 +22CC5) and their return sites its entries (d7 at the entry: 0 the line's
; head, 1 +22896, 2 +22BDE, 3 +22C46, 4 +22CC8). At an exit and at the
; continuation, the flags as the original's last flag-setting instruction leaves
; them.
;
; Declined (d7 = 0) at any entry, before any write: TF or DF set; DS other than
; SS, or at 9000h or above (its window and a word at FFFFh stay below A0000h);
; ES at 9000h or above, or other than the word at DS:CEE0h (the segment the
; emitter reloads); the screen segment DS:[22F2h] other than A000h; SP below 10h
; (the five words the walk pushes at most); the background segment DS:[4F15h]
; at 9000h or above, or its window (and the word past it) meeting the music
; driver's DOS memory block (from DRVSEG, its MCB's size; no valid MCB: declined):
; the IRQ0 footprint's class G, the row's excludes (owner decision 2026-11-27),
; whose handler accesses stay in that block (owner decision 2026-11-28). A run that would find those words
; changed under it (the walk writing its own segment words) stops loudly
; (rt_stop_unknown at the instruction).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch. Here: d4 SI, d5 BP, d6 DI, d7 and a0
; scratch, a2 the host address of the guest's SS:SP, a4 and a5 scratch.

	include	"equates.i"

	xdef	rt_hle_span_walk
	xref	rt_vram_mark
	xref	rt_stop_unknown

CSW	equ	LOADSEG+$200e		; FLIGHT.OVL's code segment here
IPB	equ	$1b830			; FLIGHT.OVL offset of CSW:0000

; d7.w = (\1 + \2) ^ 7FFFh: the index of the byte at offset \1 + \2 (16 bits,
; wrapping) from a segment base (a1 ES, a3 DS): byte (0,an,d7.w), word
; (-1,an,d7.w)
IX	macro
	move.w	\1,d7
	ifne	\2
	add.w	#\2,d7
	endc
	eor.w	#$7fff,d7
	endm
; a guest push and pop (SS:SP, a2 its host address)
PUSHW	macro
	addq.l	#2,a2
	move.w	\1,-1(a2)
	endm
POPW	macro
	move.w	-1(a2),\1
	subq.l	#2,a2
	endm
; call +22DDF, its return word the offset \1 in FLIGHT.OVL
CALLE	macro
	PUSHW	#\1-IPB
	bsr	w22DDF
	endm
; d7.w = DH
GETDH	macro
	move.w	d2,d7
	lsr.w	#8,d7
	endm
; d7.w = CH, Z set when it is 0
GETCH	macro
	move.w	d1,d7
	lsr.w	#8,d7
	endm
; AX = the next run length from the run stream (DI its byte)
GETRUN	macro
	move.w	($7ffe-$2f1c,a3),d6
	addq.w	#1,($7ffe-$2f1c,a3)
	and.w	#$ff,d0
	IX	d6,0
	move.b	(0,a1,d7.w),d0
	bne	.g\@
	or.w	#$100,d0
	IX	d6,1
	move.b	(0,a1,d7.w),d0
	addq.w	#1,($7ffe-$2f1c,a3)
.g\@:
	endm
; flags: the CCR's N Z V C into G_FL (X is no guest state)
CCRFL	macro
	move.w	ccr,d7
	and.w	#$000f,d7
	move.w	d7,G_FL(a6)
	endm

	section	.text,code

rt_hle_span_walk:
	move.w	d7,sw_entry
	tst.b	G_TF(a6)
	bne	sw_no
	tst.b	G_DF(a6)
	bne	sw_no
	move.w	G_DS(a6),d6
	cmp.w	G_SS(a6),d6
	bne	sw_no
	cmp.w	#$9000,d6
	bcc	sw_no
	move.w	G_ES(a6),d6
	cmp.w	#$9000,d6
	bcc	sw_no
	cmp.w	($7ffe-$cee0,a3),d6	; ES = DS:[CEE0h]
	bne	sw_no
	cmp.w	#$a000,($7ffe-$22f2,a3)	; the screen
	bne	sw_no
	move.w	d4,d6
	eori.w	#$7fff,d6
	cmp.w	#$10,d6
	bcs	sw_no			; SP: five pushed words without wrapping
	moveq	#0,d6
	move.w	($7ffe-$4f15,a3),d6	; the background
	cmp.w	#$9000,d6
	bcc	sw_no
	move.w	d6,sw_bgseg
	lsl.l	#4,d6
	move.l	d6,sw_bg16
	movea.l	a6,a0			; the driver's memory block (class G, owner
	suba.l	#(DRVSEG-1)*16,a0	; decision 2026-11-28): its MCB at DRVSEG - 1
	cmp.b	#'M',(a0)
	beq	.mcb
	cmp.b	#'Z',(a0)
	bne	sw_no
.mcb:	moveq	#0,d7
	move.w	-4(a0),d7		; the block's paragraphs (the MCB's word at 3)
	lsl.l	#4,d7			; [g, g + size): the background's window
	sub.l	#DRVSEG*16,d6		; [s, s + 10001h) apart from it
	cmp.l	d7,d6			; s - g
	bge	.apart
	cmp.l	#-$10001,d6
	bgt	sw_no
.apart:	movem.l	d4/a2,-(sp)
	moveq	#0,d7			; a2: the host address of SS:SP
	move.w	G_SS(a6),d7
	lsl.l	#4,d7
	moveq	#0,d6
	move.w	d4,d6
	eori.w	#$7fff,d6
	add.l	d6,d7
	movea.l	a6,a2
	suba.l	d7,a2
	move.w	a4,d4			; SI
	move.w	a5,d6			; DI
	eori.w	#$7fff,d5		; BP
	move.w	sw_entry,d7
	beq	w22780
	subq.w	#1,d7
	beq	w22896
	subq.w	#1,d7
	beq	w22BDE
	subq.w	#1,d7
	beq	w22C46
	subq.w	#1,d7
	beq	w22CC8
	move.l	#$6f50,d7		; no such entry
	bra	sw_stop

sw_no:	moveq	#0,d7
	rts

; d7 = the resume
sw_out:	movea.w	d4,a4
	movea.w	d6,a5
	movem.l	(sp)+,d4/a2
	eori.w	#$7fff,d5
	rts

; a loud stop at the guest IP in d7
sw_stop:
	move.l	#CSW,d6
	jmp	rt_stop_unknown

; --- the line's head ------------------------------------------------------
w22780:	clr.w	($7ffe-$2f36,a3)
	clr.w	($7ffe-$2f26,a3)
	clr.w	($7ffe-$2f38,a3)
	clr.b	($7fff-$2f3d,a3)
	move.w	($7ffe-$2f1c,a3),d3	; BX = [2F1Ch]
	addq.w	#2,($7ffe-$2f1c,a3)
	IX	d3,0
	move.b	(0,a1,d7.w),d2		; DL = ES:[BX]
	move.b	d2,($7fff-$2f3c,a3)
	and.w	#$ff,d0
	IX	d3,1
	move.b	(0,a1,d7.w),d0
	bne	w227BB
	or.w	#$100,d0
	IX	d3,2
	move.b	(0,a1,d7.w),d0
	addq.w	#1,($7ffe-$2f1c,a3)
w227BB:	move.w	d0,($7ffe-$2f22,a3)
	tst.b	d2
	bpl	w227CE
	move.w	d0,($7ffe-$2f26,a3)
	cmp.w	($7ffe-$4f1d,a3),d0
	bcc	w22D32
w227CE:	move.w	#$39dc,d5
	move.w	#$3f1c,d4

; --- the event loop: the next edge of the two lists -------------------------
w227D4:	cmp.w	($7ffe-$445e,a3),d4
	bcs	w227E3
	cmp.w	($7ffe-$445c,a3),d5
	bcs	w227FF
	bra	w22CBD
w227E3:	cmp.w	($7ffe-$445c,a3),d5
	bcs	w227F1
	IX	d4,2
	move.w	(-1,a3,d7.w),d6		; DI = [SI+2]
	IX	d6,0
	move.w	(-1,a1,d7.w),d0		; AX = ES:[DI]
	bra	w2280A
w227F1:	IX	d4,2
	move.w	(-1,a3,d7.w),d6
	IX	d6,0
	move.w	(-1,a1,d7.w),d0
	IX	d5,1
	move.w	(-1,a3,d7.w),d3		; BX = SS:[BP+1]
	IX	d3,0
	cmp.w	(-1,a1,d7.w),d0
	bls	w2280A
w227FF:	IX	d5,1
	move.w	(-1,a3,d7.w),d6		; DI = SS:[BP+1]
	IX	d6,0
	move.w	(-1,a1,d7.w),d0
	addq.w	#3,d5
	bra	w2280D
w2280A:	addq.w	#4,d4
w2280D:	move.b	d0,d3
	and.b	#$7f,d3
	move.b	d3,($7fff-$2f1e,a3)
	IX	d6,2
	move.b	(0,a1,d7.w),d3
	and.w	#$ff,d3
	move.w	d3,($7ffe-$2f20,a3)
	rol.w	#8,d0
	rol.w	#1,d0
	and.w	#$1ff,d0
	move.w	d0,($7ffe-$2f28,a3)
	cmp.w	($7ffe-$2f22,a3),d0
	bcs	w228CE
	move.w	d0,($7ffe-$2f24,a3)
w22836:	neg.b	($7fff-$2f3c,a3)
	bpl	w2288B
	move.w	($7ffe-$2f22,a3),d0
	move.w	d0,($7ffe-$2f28,a3)
	CALLE	$22845
	move.w	($7ffe-$2f22,a3),d0
	cmp.w	($7ffe-$4f1d,a3),d0
	bcc	w22D32
	GETRUN
	add.w	d0,($7ffe-$2f26,a3)
	add.w	d0,($7ffe-$2f22,a3)
	move.w	($7ffe-$2f22,a3),d0
	cmp.w	($7ffe-$4f1d,a3),d0
	bcc	w22D32
	move.w	($7ffe-$2f24,a3),d0
	cmp.w	($7ffe-$2f22,a3),d0
	bcc	w22836
	move.w	d0,($7ffe-$2f28,a3)
	bra	w228CE
w2288B:	move.w	($7ffe-$2f38,a3),d0
	cmp.w	#-1,d0
	bne	w22896
	; exit 1, the call at +22893: CMP AX,FFFFh equal
	move.b	#4,G_FL+1(a6)
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	moveq	#1,d7
	bra	sw_out
w22896:	move.w	d0,($7ffe-$2f38,a3)
	move.w	d0,d3
	IX	d3,$304c
	move.b	#$ff,(0,a3,d7.w)
	GETRUN
	add.w	d0,($7ffe-$2f22,a3)
	move.w	($7ffe-$2f24,a3),d0
	cmp.w	($7ffe-$2f22,a3),d0
	bcc	w22836
	move.w	d0,($7ffe-$2f28,a3)
w228CE:	move.w	($7ffe-$2f20,a3),d6
	cmp.w	#$f8,d6
	bhi	w228F2
	cmp.w	#$80,d6
	bcs	w229D5
	move.w	d6,d3
	IX	d6,$304c
	tst.b	(0,a3,d7.w)
	bne	w22BA2
	bra	w22C2F

; an edge of a polygon's outline (DI = -[2F20h] & FFh)
w228F2:	neg.w	d6
	and.w	#$ff,d6
	move.w	d6,d0
	move.w	($7ffe-$2f1e,a3),d3
	add.w	d3,d3
	IX	d3,$2bd9
	move.w	(-1,a3,d7.w),d3
	add.w	d3,d6
	IX	d3,0
	move.w	(-1,a1,d7.w),d2		; DX = ES:[BX]
	IX	d3,$a
	cmp.b	(0,a1,d7.w),d0
	beq	w22935
	bhi	w22965
w22911:	addq.w	#1,d3
	IX	d3,$a
	lea	(0,a1,d7.w),a0
	cmp.b	(a0),d0
	bcs	w22911
	beq	w22925
	move.b	(a0),d7			; XCHG ES:[BX+0Ah],AL
	move.b	d0,(a0)
	move.b	d7,d0
	tst.b	d0
	bne	w22911
	bra	w227D4
w22925:	IX	d3,$b
	move.b	(0,a1,d7.w),d0
	IX	d3,$a
	move.b	d0,(0,a1,d7.w)
	addq.w	#1,d3
	tst.b	d0
	bne	w22925
	bra	w227D4
w22935:	IX	d3,$b
	move.b	(0,a1,d7.w),d1		; CL
	bne	w22950
	IX	d3,$a
	move.b	d1,(0,a1,d7.w)
	move.w	($7ffe-$2f1e,a3),d3
	IX	d3,$2cd9
	clr.b	(0,a3,d7.w)
	subq.b	#1,($7fff-$2d5f,a3)
	bra	w22999
w22950:	IX	d3,$b
	lea	(0,a1,d7.w),a0		; ES:[BX+0Bh]
	ror.w	#8,d1
	move.b	(a0),d1			; CH
	ror.w	#8,d1
	IX	d3,$a
	move.b	(a0),(0,a1,d7.w)
	addq.w	#1,d3
	tst.b	(a0)
	bne	w22950
	move.w	d6,d3
	sub.w	d0,d3
	add.w	d1,d3
	bra	w2298D
w22965:	IX	d3,$a
	move.b	(0,a1,d7.w),d1		; CL
	ror.w	#8,d1
	move.b	d0,d1			; CH = AL
	ror.w	#8,d1
w2296B:	IX	d3,$a
	lea	(0,a1,d7.w),a0
	ror.w	#8,d1
	move.b	(a0),d7
	move.b	d1,(a0)			; XCHG ES:[BX+0Ah],CH
	move.b	d7,d1
	ror.w	#8,d1
	addq.w	#1,d3
	GETCH
	bne	w2296B
	tst.b	d1
	bne	w22987
	move.w	($7ffe-$2f1e,a3),d3
	IX	d3,$2cd9
	move.b	#1,(0,a3,d7.w)
	addq.b	#1,($7fff-$2d5f,a3)
	bra	w22999
w22987:	move.w	d6,d3
	sub.w	d0,d6
	add.w	d1,d6
w2298D:	IX	d6,1			; AL = ES:[DI+1], XCHG ES:[BX+1],AL,
	lea	(0,a1,d7.w),a0		; ES:[DI+1] = AL
	IX	d3,1
	lea	(0,a1,d7.w),a4
	move.b	(a0),d0
	move.b	(a4),d7
	move.b	d0,(a4)
	move.b	d7,d0
	move.b	d0,(a0)
w22999:	move.b	d2,d3
	and.w	#$ff,d3
	cmp.w	($7ffe-$2f38,a3),d3
	bne	w229B6
	IX	d3,$2fcc
	lea	(0,a3,d7.w),a0
	GETDH
	cmp.b	(a0),d7
	bne	w229B6
	PUSHW	d6
	CALLE	$229ad
	POPW	d6
	move.w	($7ffe-$2f38,a3),d3
	IX	d3,$2fcc
	ror.w	#8,d2
	move.b	(0,a3,d7.w),d2		; DH
	ror.w	#8,d2
w229B6:	add.w	d3,d3
	IX	d3,$29c6
	move.w	(-1,a3,d7.w),d3
	GETDH
	add.w	d7,d3
	add.w	d7,d3
	IX	d6,1			; AL = ES:[DI+1], XCHG ES:[BX+25h],AL,
	lea	(0,a1,d7.w),a0		; ES:[DI+1] = AL
	IX	d3,$25
	lea	(0,a1,d7.w),a4
	move.b	(a0),d0
	move.b	(a4),d7
	move.b	d0,(a4)
	move.b	d7,d0
	move.b	d0,(a0)
	bra	w227D4

; an edge of a surface (DI = [2F20h] below 80h): its edge count and depths
w229D5:	IX	d6,$2f4c
	move.b	(0,a3,d7.w),d1		; CL = [DI+2F4Ch]
	add.w	d6,d6
	IX	d6,$29c6
	move.w	(-1,a3,d7.w),d6		; DI = [DI+29C6h]
	move.w	($7ffe-$2f1e,a3),d3
	add.w	d3,d3
	IX	d6,$10
	move.w	(-1,a1,d7.w),d7
	add.w	d7,d3
	add.w	d7,d3
	add.w	d6,d3
	IX	d3,$27
	move.w	(-1,a1,d7.w),d2		; DX = ES:[BX+27h]
	move.w	($7ffe-$2f20,a3),d3
	tst.b	d1
	bne	w22A18
	IX	d6,$17
	move.w	d2,(-1,a1,d7.w)
	IX	d3,$2f4c
	lea	(0,a3,d7.w),a0
	addq.b	#1,(a0)
	GETDH
	beq	w22A11
	addq.b	#1,(a0)
	cmp.b	d7,d2
	bls	w22A11
	ror.w	#8,d2			; XCHG DH,DL
w22A11:	IX	d3,$2fcc
	move.b	d2,(0,a3,d7.w)
	bra	w22C2F
w22A18:	cmp.b	#1,d1
	bne	w22AB6
	IX	d6,$17
	cmp.b	(0,a1,d7.w),d2
	bne	w22A54
	GETDH
	bne	w22A31
	IX	d3,$2f4c
	clr.b	(0,a3,d7.w)		; [BX+2F4Ch] = DH, 0
	bra	w22BA2
w22A31:	cmp.w	($7ffe-$2f38,a3),d3
	bne	w22A49
	tst.b	($7fff-$2f3c,a3)
	bmi	w22A49
	PUSHW	d6
	PUSHW	d2
	CALLE	$22a43
	POPW	d2
	POPW	d6
	move.w	($7ffe-$2f20,a3),d3
w22A49:	IX	d3,$2fcc
	lea	(0,a3,d7.w),a0
	GETDH
	move.b	d7,(a0)
	IX	d6,$17
	lea	(0,a1,d7.w),a0
	GETDH
	move.b	d7,(a0)
	bra	w227D4
w22A54:	IX	d6,$17
	lea	(0,a1,d7.w),a0
	GETDH
	cmp.b	(a0),d7
	bne	w22A7D
	cmp.w	($7ffe-$2f38,a3),d3
	bne	w22A72
	tst.b	($7fff-$2f3c,a3)
	bmi	w22A72
	PUSHW	d6
	PUSHW	d2
	CALLE	$22a6c
	POPW	d2
	POPW	d6
	move.w	($7ffe-$2f20,a3),d3
w22A72:	IX	d3,$2fcc
	move.b	d2,(0,a3,d7.w)
	IX	d6,$17
	move.b	d2,(0,a1,d7.w)
	bra	w227D4
w22A7D:	IX	d6,$18
	move.w	d2,(-1,a1,d7.w)
	IX	d3,$2f4c
	lea	(0,a3,d7.w),a0
	addq.b	#1,(a0)
	GETDH
	beq	w22A93
	addq.b	#1,(a0)
	cmp.b	d7,d2
	bls	w22A93
	ror.w	#8,d2
w22A93:	IX	d3,$2fcc
	cmp.b	(0,a3,d7.w),d2
	bcc	w22AB3
	cmp.w	($7ffe-$2f38,a3),d3
	bne	w22AAF
	tst.b	($7fff-$2f3c,a3)
	bmi	w22AAF
	PUSHW	d2
	CALLE	$22aaa
	POPW	d2
	move.w	($7ffe-$2f20,a3),d3
w22AAF:	IX	d3,$2fcc
	move.b	d2,(0,a3,d7.w)
w22AB3:	bra	w227D4
w22AB6:	IX	d6,$17
	cmp.b	(0,a1,d7.w),d2
	beq	w22AFC
	addq.w	#1,d6
	subq.b	#1,d1
	bne	w22AB6
	IX	d3,$2f4c
	lea	(0,a3,d7.w),a0
	cmp.b	#$10,(a0)
	beq	w22AF2
	addq.b	#1,(a0)
	IX	d6,$17
	move.b	d2,(0,a1,d7.w)
	IX	d3,$2fcc
	cmp.b	(0,a3,d7.w),d2
	bcc	w22AF2
	cmp.w	($7ffe-$2f38,a3),d3
	bne	w22AEE
	tst.b	($7fff-$2f3c,a3)
	bmi	w22AEE
	PUSHW	d6
	PUSHW	d2
	CALLE	$22ae8
	POPW	d2
	POPW	d6
	move.w	($7ffe-$2f20,a3),d3
w22AEE:	IX	d3,$2fcc
	move.b	d2,(0,a3,d7.w)
w22AF2:	GETDH
	bne	w22B8F
	bra	w227D4
w22AFC:	IX	d6,$18
	move.b	(0,a1,d7.w),d0
	IX	d6,$17
	move.b	d0,(0,a1,d7.w)
	addq.w	#1,d6
	subq.b	#1,d1
	bne	w22AFC
	IX	d3,$2f4c
	subq.b	#1,(0,a3,d7.w)
	subq.w	#1,d6
	IX	d3,$2fcc
	cmp.b	(0,a3,d7.w),d2
	bne	w22AF2
	cmp.w	($7ffe-$2f38,a3),d3
	bne	w22B2C
	tst.b	($7fff-$2f3c,a3)
	bmi	w22B2C
	PUSHW	d6
	PUSHW	d2
	CALLE	$22b26
	POPW	d2
	POPW	d6
	move.w	($7ffe-$2f20,a3),d3
w22B2C:	GETDH
	beq	w22B43
	cmp.b	d2,d7
	bhi	w22B43
	IX	d3,$2fcc
	lea	(0,a3,d7.w),a0
	GETDH
	move.b	d7,(a0)
	IX	d6,$17
	lea	(0,a1,d7.w),a0
	GETDH
	move.b	d7,(a0)
	IX	d3,$2f4c
	addq.b	#1,(0,a3,d7.w)
	bra	w227D4
w22B43:	IX	d3,$2f4c
	move.b	(0,a3,d7.w),d1
	subq.w	#1,d6
	IX	d6,$17
	move.b	(0,a1,d7.w),d0
w22B4C:	subq.w	#1,d6
	subq.b	#1,d1
	beq	w22B60
w22B51:	IX	d6,$17
	cmp.b	(0,a1,d7.w),d0
	bls	w22B4C
	move.b	(0,a1,d7.w),d0
	subq.w	#1,d6
	subq.b	#1,d1
	bne	w22B51
w22B60:	IX	d3,$2fcc
	move.b	d0,(0,a3,d7.w)
	GETDH
	bne	w22B6B
	bra	w227D4
w22B6B:	cmp.b	d0,d7			; DH (GETDH above)
	bcc	w22B8F
	IX	d3,$2fcc
	lea	(0,a3,d7.w),a0
	GETDH
	move.b	d7,(a0)
	move.w	d3,d6
	add.w	d6,d6
	IX	d6,$29c6
	move.w	(-1,a3,d7.w),d3
	lsr.w	#1,d6
	IX	d6,$2f4c
	move.b	(0,a3,d7.w),d7
	and.w	#$ff,d7
	add.w	d7,d3
	IX	d3,$17
	lea	(0,a1,d7.w),a0
	GETDH
	move.b	d7,(a0)
	IX	d6,$2f4c
	addq.b	#1,(0,a3,d7.w)
	bra	w227D4
w22B8F:	GETDH				; DL = DH, DH = 0
	move.w	d7,d2
	IX	d3,$2f4c
	move.b	(0,a3,d7.w),d1
	add.w	d3,d3
	IX	d3,$29c6
	move.w	(-1,a3,d7.w),d6
	lsr.w	#1,d3
	bra	w22A18

; the active stack: a surface leaves (BX)
w22BA2:	clr.b	d0
	IX	d3,$304c
	lea	(0,a3,d7.w),a0
	move.b	(a0),d0			; XCHG [BX+304Ch],AL (AL 0)
	clr.b	(a0)
	and.w	#$ff,d0
	cmp.w	($7ffe-$2f38,a3),d3
	bne	w22BE1
	tst.b	($7fff-$2f3d,a3)
	beq	w22BCB
	move.w	($7ffe-$2f36,a3),d3
	subq.w	#2,($7ffe-$2f36,a3)
	subq.b	#1,($7fff-$2f3d,a3)
	IX	d3,$324c
	move.w	(-1,a3,d7.w),d0
	bra	w22CA4
w22BCB:	tst.b	($7fff-$2f3c,a3)
	bpl	w22BDB
	move.w	#-1,d0
	move.w	d0,($7ffe-$2f38,a3)
	bra	w227D4
w22BDB:	; exit 2, the call at +22BDB: TEST BYTE [2F3Ch],FFh, SF clear
	move.b	($7fff-$2f3c,a3),d7
	move.b	d7,G_PF(a6)
	clr.b	G_AF(a6)
	tst.b	d7
	CCRFL
	moveq	#2,d7
	bra	sw_out
w22BDE:	bra	w22CA4
w22BE1:	cmp.w	#$80,d3
	bne	w22BFF
	move.w	($7ffe-$2f38,a3),d3
	cmp.w	#-1,d3
	beq	w22BFF
	tst.w	d3
	beq	w22BFF
	IX	d3,$304c
	move.b	d0,(0,a3,d7.w)
	exg	d3,d0
	IX	d3,$324c
	move.w	d0,(-1,a3,d7.w)
	bra	w22BCB
w22BFF:	move.w	($7ffe-$2f36,a3),d3
	subq.w	#2,($7ffe-$2f36,a3)
	cmp.w	d0,d3
	beq	w22C21
	IX	d3,$324c
	move.w	(-1,a3,d7.w),d2
	move.w	d0,d3
	IX	d3,$324c
	move.w	d2,(-1,a3,d7.w)
	exg	d2,d3
	IX	d3,$304c
	move.b	d2,(0,a3,d7.w)
	move.b	#1,($7fff-$2f3d,a3)
w22C21:	subq.b	#1,($7fff-$2f3d,a3)
	bpl	w22C2C
	clr.b	($7fff-$2f3d,a3)
w22C2C:	bra	w227D4
; a surface enters (BX)
w22C2F:	move.w	($7ffe-$2f38,a3),d0
	cmp.w	#-1,d0
	beq	w22C69
	tst.w	d0
	bne	w22C43
	exg	d3,d0
	IX	d3,$304c
	clr.b	(0,a3,d7.w)
	bra	w22CA4
w22C43:	; exit 3, the call at +22C43: OR AX,AX, not 0
	move.b	d0,G_PF(a6)
	clr.b	G_AF(a6)
	tst.w	d0
	CCRFL
	moveq	#3,d7
	bra	sw_out
w22C46:	cmp.w	($7ffe-$2f38,a3),d0
	beq	w22C69
	addq.w	#2,($7ffe-$2f36,a3)
	move.w	($7ffe-$2f36,a3),d3
	addq.b	#1,($7fff-$2f3d,a3)
	move.w	($7ffe-$2f38,a3),d2
	IX	d3,$324c
	move.w	d2,(-1,a3,d7.w)
	exg	d2,d3
	IX	d3,$304c
	move.b	d2,(0,a3,d7.w)
	bra	w22CA4
w22C69:	clr.b	($7fff-$2f3d,a3)
	addq.w	#2,($7ffe-$2f36,a3)
	move.w	($7ffe-$2f36,a3),d0
	IX	d3,$304c
	move.b	d0,(0,a3,d7.w)
	exg	d3,d0
	IX	d3,$324c
	move.w	d0,(-1,a3,d7.w)
	cmp.w	#$80,d0
	beq	w22C87
	bra	w227D4
w22C87:	cmp.w	#2,($7ffe-$2f36,a3)
	beq	w227D4
	move.w	($7ffe-$2f38,a3),d7
	cmp.w	#-1,d7
	beq	w227D4
	; exit 4, the call at +22C95: CMP WORD [2F38h],-1, not equal
	move.l	d6,-(sp)
	move.w	d7,d6
	addq.w	#1,d6			; the result
	move.b	d6,G_PF(a6)
	eor.b	d7,d6
	eor.b	#$ff,d6
	move.b	d6,G_AF(a6)
	move.l	(sp)+,d6
	cmp.w	#-1,d7
	CCRFL
	moveq	#4,d7
	bra	sw_out
w22CA4:	tst.b	($7fff-$2f3c,a3)
	bmi	w22CB0
	PUSHW	d0
	CALLE	$22caf
	POPW	d0
w22CB0:	move.w	d0,($7ffe-$2f38,a3)
	move.w	d0,d3
	IX	d3,$304c
	move.b	#$ff,(0,a3,d7.w)
	bra	w227D4

; --- both lists done: the rest of the line ---------------------------------
w22CBD:	move.w	($7ffe-$2f38,a3),d0
	cmp.w	#-1,d0
	bne	w22CCB
	; exit 5, the call at +22CC5: CMP AX,FFFFh equal
	move.b	#4,G_FL+1(a6)
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	moveq	#5,d7
	bra	sw_out
w22CC8:	move.w	d0,($7ffe-$2f38,a3)
w22CCB:	neg.b	($7fff-$2f3c,a3)
	bmi	w22CFB
	move.w	($7ffe-$2f22,a3),d0
	cmp.w	($7ffe-$4f1d,a3),d0
	bcc	w22D32
	GETRUN
	add.w	d0,($7ffe-$2f22,a3)
	bra	w22CCB
w22CFB:	move.w	($7ffe-$2f22,a3),d0
	move.w	d0,($7ffe-$2f28,a3)
	CALLE	$22d04
	move.w	($7ffe-$2f22,a3),d0
	cmp.w	($7ffe-$4f1d,a3),d0
	bcc	w22D32
	GETRUN
	add.w	d0,($7ffe-$2f22,a3)
	add.w	d0,($7ffe-$2f26,a3)
	bra	w22CCB

; --- the line's end ---------------------------------------------------------
w22D32:	clr.w	d0
	tst.b	($7fff-$2d5f,a3)
	beq	w22D95
	clr.b	($7fff-$2d5f,a3)
	move.w	($7ffe-$2d59,a3),d1
w22D42:	move.w	d1,d3
	IX	d3,$2cd9
	tst.b	(0,a3,d7.w)
	beq	w22D93
	clr.b	(0,a3,d7.w)
	add.w	d3,d3
	IX	d3,$2bd9
	move.w	(-1,a3,d7.w),d3
	IX	d3,0
	move.w	(-1,a1,d7.w),d2		; DX = ES:[BX]
	IX	d3,$a
	move.w	(-1,a1,d7.w),d6
	and.w	#$ff,d6
	add.w	d3,d6
	move.w	d0,(-1,a1,d7.w)		; ES:[BX+0Ah..11h] = 0
	IX	d3,$c
	move.w	d0,(-1,a1,d7.w)
	IX	d3,$e
	move.w	d0,(-1,a1,d7.w)
	IX	d3,$10
	move.w	d0,(-1,a1,d7.w)
	move.b	d2,d3
	and.w	#$ff,d3
	add.w	d3,d3
	IX	d3,$29c6
	move.w	(-1,a3,d7.w),d3
	GETDH
	add.w	d7,d3
	add.w	d7,d3
	IX	d6,1			; DL = ES:[DI+1], XCHG ES:[BX+25h],DL,
	lea	(0,a1,d7.w),a0		; ES:[DI+1] = DL
	IX	d3,$25
	lea	(0,a1,d7.w),a4
	move.b	(a0),d2
	move.b	(a4),d7
	move.b	d2,(a4)
	move.b	d7,d2
	move.b	d2,(a0)
w22D93:	subq.w	#1,d1
	bne	w22D42
w22D95:	move.w	($7ffe-$2f38,a3),d4
	cmp.w	#-1,d4
	beq	w22DAC
	IX	d4,$304c
	move.b	d0,(0,a3,d7.w)
	cmp.w	#$80,d4
	bcc	w22DAC
	IX	d4,$2f4c
	move.b	d0,(0,a3,d7.w)
w22DAC:	move.w	($7ffe-$2f36,a3),d4
	beq	w22DCB
w22DB4:	IX	d4,$324c
	move.w	(-1,a3,d7.w),d3
	IX	d3,$304c
	move.b	d0,(0,a3,d7.w)
	cmp.w	#$80,d3
	bcc	w22DC6
	IX	d3,$2f4c
	move.b	d0,(0,a3,d7.w)
w22DC6:	subq.w	#2,d4
	bne	w22DB4
w22DCB:	addq.w	#1,($7ffe-$2f30,a3)
	add.w	#$140,($7ffe-$2f32,a3)
	move.w	($7ffe-$4f1d,a3),d0
	; the continuation at +22DDC: ADD [2F34h],AX
	move.w	($7ffe-$2f34,a3),d7
	move.b	d7,G_AF(a6)
	eor.b	d0,G_AF(a6)
	add.w	d0,d7
	move.w	ccr,G_FL(a6)
	and.b	#$0f,G_FL+1(a6)
	move.w	d7,($7ffe-$2f34,a3)
	move.b	d7,G_PF(a6)
	eor.b	d7,G_AF(a6)
	moveq	#6,d7
	bra	sw_out

; --- +22DDF: the span from [2F26h] to [2F28h], if any, in the top surface's
; colour; a guest call (its return word pushed by CALLE), RET pops it --------
w22DDF:	move.w	($7ffe-$2f28,a3),d1
	move.w	($7ffe-$2f26,a3),d2
	sub.w	d2,d1
	bhi	w22DEC
	subq.l	#2,a2
	rts
w22DEC:	move.b	($7fff-$4f14,a3),d0
	and.w	#$ff,d0
	move.w	($7ffe-$2f38,a3),d3
	beq	w22E1B
	cmp.w	#$80,d3
	bcs	w22E09
	sub.w	#$80,d3
	IX	d3,$4764
	move.b	(0,a3,d7.w),d0
	bra	w22E1B
w22E09:	IX	d3,$2fcc
	move.b	(0,a3,d7.w),d0
	add.w	d3,d3
	IX	d3,$29c6
	move.w	(-1,a3,d7.w),d6
	add.w	d0,d6
	add.w	d0,d6
	IX	d6,$25
	move.b	(0,a1,d7.w),d0
w22E1B:	move.w	d0,d7			; AH = AL (AH 0)
	lsl.w	#8,d7
	or.w	d7,d0
	GETCH
	beq	w22E3E
	sub.w	#$ff,d1
	sub.w	#$ff,($7ffe-$2f28,a3)
	PUSHW	#$22e2e-IPB
	bsr	w22E3E
	add.w	#$ff,($7ffe-$2f28,a3)
	move.w	($7ffe-$2f28,a3),d1
	move.w	($7ffe-$2f26,a3),d2
	sub.w	d2,d1
; +22E3E: the span list at ES:[2F44h] (a byte count, a colour) merged with the
; span (CX bytes from DX, colour AL), the pixels drawn where it differs
w22E3E:	move.w	($7ffe-$2f44,a3),d6
	IX	d6,0
	move.w	(-1,a1,d7.w),d3
	move.w	d3,d7
	lsr.w	#8,d7
	cmp.b	d7,d0
	bne	w22E4D
	tst.b	d0
	bne	w22E95
w22E4D:	IX	d6,0
	sub.b	d1,(0,a1,d7.w)
	bcc	w22ECC
	cmp.w	($7ffe-$2f48,a3),d6
	beq	w22EBA
	addq.w	#2,d6
w22E5B:	move.w	d6,($7ffe-$2f44,a3)
	addq.b	#1,d3
	ror.w	#8,d1
	add.b	d3,d1			; CH + BL
	ror.w	#8,d1
	sub.b	d3,d1			; CL - BL
	beq	w22ECC
	IX	d6,0
	move.w	(-1,a1,d7.w),d3
	move.w	d3,d7
	lsr.w	#8,d7
	cmp.b	d7,d0
	bne	w22E4D
	tst.b	d0
	beq	w22E4D
	ror.w	#8,d3			; BH = CL
	move.b	d1,d3
	ror.w	#8,d3
	GETCH				; CL = CH, CH = 0
	move.w	d7,d1
	cmpi.w	#$a000,($7ffe-$22f2,a3)
	bne	sw_s22E78
	move.w	($7ffe-$2f32,a3),d6
	add.w	d2,d6
	add.w	d1,d2
	bsr	sw_fill
	move.w	($7ffe-$cee0,a3),d7
	cmp.w	G_ES(a6),d7
	bne	sw_s22E8B
	move.w	($7ffe-$2f44,a3),d6
	move.w	d3,d7			; CL = BH
	lsr.w	#8,d7
	move.b	d7,d1
w22E95:	IX	d6,0
	sub.b	d1,(0,a1,d7.w)
	bcc	w22F02
	cmp.w	($7ffe-$2f48,a3),d6
	beq	w22EC0
	addq.w	#2,d6
w22EA3:	move.w	d6,($7ffe-$2f44,a3)
	addq.b	#1,d3
	sub.b	d3,d1
	beq	w22F02
	and.w	#$ff,d3
	add.w	d3,d2
	IX	d6,0
	move.w	(-1,a1,d7.w),d3
	move.w	d3,d7
	lsr.w	#8,d7
	cmp.b	d7,d0
	bne	w22E4D
	bra	w22E95
w22EBA:	move.w	($7ffe-$2f4a,a3),d6
	bra	w22E5B
w22EC0:	move.w	($7ffe-$2f4a,a3),d6
	bra	w22EA3
w22EC6:	move.w	($7ffe-$2f4a,a3),d6
	bra	w22F1F
w22ECC:	GETCH				; CL + CH, CH = 0
	add.b	d7,d1
	and.w	#$ff,d1
	cmpi.w	#$a000,($7ffe-$22f2,a3)
	bne	sw_s22ED0
	move.w	($7ffe-$2f32,a3),d6
	add.w	d2,d6
	tst.b	d0
	bne	w22EF7
	move.w	d4,d3			; colour 0: the background, DS:SI from
	PUSHW	G_DS(a6)		; [4F15h]:[2F34h] + DX
	move.w	($7ffe-$2f34,a3),d4
	add.w	d2,d4
	move.w	($7ffe-$4f15,a3),d7
	cmp.w	sw_bgseg,d7
	bne	sw_s22EE7
	bsr	sw_copy
	subq.l	#2,a2			; POP DS: the DS pushed
	move.w	d3,d4
	bra	w22EFE
w22EF7:	bsr	sw_fill
w22EFE:	move.w	($7ffe-$cee0,a3),d7
	cmp.w	G_ES(a6),d7
	bne	sw_s22EFE
w22F02:	move.w	($7ffe-$2f46,a3),d6
	move.w	($7ffe-$2f28,a3),d1
	sub.w	($7ffe-$2f26,a3),d1
	subq.w	#1,d1
	IX	d6,0
	move.b	d1,(0,a1,d7.w)
	IX	d6,1
	move.b	d0,(0,a1,d7.w)
	cmp.w	($7ffe-$2f48,a3),d6
	beq	w22EC6
	addq.w	#2,d6
w22F1F:	move.w	d6,($7ffe-$2f46,a3)
	move.w	($7ffe-$2f28,a3),d1
	move.w	d1,($7ffe-$2f26,a3)
	subq.l	#2,a2
	rts

sw_s22E78:
	move.l	#$22e78-IPB,d7
	bra	sw_stop
sw_s22E8B:
	move.l	#$22e8b-IPB,d7
	bra	sw_stop
sw_s22ED0:
	move.l	#$22ed0-IPB,d7
	bra	sw_stop
sw_s22EE7:
	move.l	#$22ee7-IPB,d7
	bra	sw_stop
sw_s22EFE:
	move.l	#$22efe-IPB,d7
	bra	sw_stop

; REP STOSB/STOSW of AL (AH = AL) at A000h:DI, CX bytes (d1.w; the odd byte
; first, then words): DI + CX, CX 0, the bytes marked (rt_vram_mark). A word
; at FFFFh writes A0000h + FFFFh and B0000h (docs/x86-notes.md). d7 a0 a4 a5
; clobbered.
sw_fill:
	moveq	#0,d7
	move.w	d1,d7
	beq	.done
	bsr	sw_mark
	movem.l	d2-d3,-(sp)
	moveq	#0,d2
	move.w	d6,d2			; DI
	move.l	d2,d3
	add.l	d7,d3
	cmp.l	#$10000,d3
	bhi	.wrap
	movea.l	a6,a0
	suba.l	#$a0000-1,a0
	suba.l	d2,a0			; one past DI's byte (the bytes go down)
	bsr	hfill
	bra	.next
.wrap:	move.w	d7,d3
	lsr.w	#1,d3
	bcc	.w3
	bsr	vga_at
	move.b	d0,(a0)
	addq.w	#1,d2
	bra	.w3
.w2:	bsr	vga_at
	move.b	d0,(a0)
	move.b	d0,-1(a0)
	addq.w	#2,d2
.w3:	dbf	d3,.w2
.next:	movem.l	(sp)+,d2-d3
	add.w	d1,d6
	clr.w	d1
.done:	rts

; MOVSB, REP MOVSW from [4F15h]:SI (sw_bg16) to A000h:DI, CX bytes (d1.w): DI
; and SI + CX, CX 0, the bytes marked. A word at offset FFFFh reads or writes
; its segment's FFFFh and 10000h. d7 a0 a4 a5 clobbered.
sw_copy:
	moveq	#0,d7
	move.w	d1,d7
	beq	.done
	bsr	sw_mark
	movem.l	d2-d3,-(sp)
	moveq	#0,d2
	move.w	d6,d2			; DI
	moveq	#0,d3
	move.w	d4,d3			; SI
	movea.l	d2,a0
	adda.l	d7,a0
	cmpa.l	#$10000,a0
	bhi	.wrap
	movea.l	d3,a0
	adda.l	d7,a0
	cmpa.l	#$10000,a0
	bhi	.wrap
	movea.l	a6,a0
	suba.l	#$a0000-1,a0
	suba.l	d2,a0
	movea.l	a6,a4
	suba.l	sw_bg16,a4
	suba.l	d3,a4
	addq.l	#1,a4
	bsr	hcopy
	bra	.next
.wrap:	move.l	d1,-(sp)
	move.w	d7,d1
	lsr.w	#1,d1
	bcc	.w3
	bsr	bg_at
	bsr	vga_at
	move.b	(a4),(a0)
	addq.w	#1,d2
	addq.w	#1,d3
	bra	.w3
.w2:	bsr	bg_at
	bsr	vga_at
	move.b	(a4),(a0)
	move.b	-1(a4),-1(a0)
	addq.w	#2,d2
	addq.w	#2,d3
.w3:	dbf	d1,.w2
	move.l	(sp)+,d1
.next:	movem.l	(sp)+,d2-d3
	add.w	d1,d6
	add.w	d1,d4
	clr.w	d1
.done:	rts

; a0 = the host address of A000h:d2.w
vga_at:	moveq	#0,d7
	move.w	d2,d7
	movea.l	a6,a0
	suba.l	#$a0000,a0
	suba.l	d7,a0
	rts
; a4 = the host address of the background's segment:d3.w
bg_at:	moveq	#0,d7
	move.w	d3,d7
	movea.l	a6,a4
	suba.l	sw_bg16,a4
	suba.l	d7,a4
	rts

; mark A000h:DI (d6.w), d7.l bytes (rt_vram_mark); d6 d7 kept
sw_mark:
	movem.l	d6-d7,-(sp)
	move.l	d7,d6
	move.w	2(sp),d7
	suba.l	a0,a0
	jsr	rt_vram_mark
	movem.l	(sp)+,d6-d7
	rts

; d7.l bytes of AL at a0 - 1 downwards (the guest's ascending bytes); d2 d3 d7
; a0 clobbered
hfill:	moveq	#0,d2
	move.b	d0,d2
	move.w	d2,d3
	lsl.w	#8,d3
	or.w	d3,d2
	move.w	d2,d3
	swap	d2
	move.w	d3,d2
	move.w	d7,d3
	lsr.w	#2,d3
	bra	.l1
.l0:	move.l	d2,-(a0)
.l1:	dbf	d3,.l0
	and.w	#3,d7
	bra	.b1
.b0:	move.b	d2,-(a0)
.b1:	dbf	d7,.b0
	rts

; d7.l bytes from a4 - 1 to a0 - 1 downwards; d3 d7 a0 a4 clobbered
hcopy:	move.w	d7,d3
	lsr.w	#2,d3
	bra	.l1
.l0:	move.l	-(a4),-(a0)
.l1:	dbf	d3,.l0
	and.w	#3,d7
	bra	.b1
.b0:	move.b	-(a4),-(a0)
.b1:	dbf	d7,.b0
	rts

	section	.bss,bss

sw_bg16:	ds.l	1		; the background segment * 16
sw_bgseg:	ds.w	1
sw_entry:	ds.w	1
