; Native compute row (annotations/hle.csv kind compute, resume continue; Secret
; Weapons of the Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py),
; on the generated state-block equates. Owner decision 2026-11-25 (docs/design.md, "P8
; hand natives"): FLIGHT's starfield.
;
; rt_hle_starfield: FLIGHT.OVL+1B0CF..+1B79C (the routine at +1B0C8 after its pushes),
; to its continuation at +1B79E (POP ES). The routine clears the 200h-word table at
; DS:35ECh, takes ES from [22F2] and swaps the two star lists in CS ([2311] the list
; it writes, its pointer [230F]; [2313] last frame's; [D5EE] not 0 empties last
; frame's). The view's offset per axis (x 2EF2h, 2EF8h, 2EFEh; y +2; z +4) is the
; high word of the sum of the three words negated, each times 4000h, at
; [2625]/[262B], [2627]/[262D], [2629]/[262F]. Three passes of a 16 by 16 grid,
; stepping both counters ([2621] outer, [2623] inner) by [22F0], take a star a cell
; (DI twice its number in the pass; its byte at DS:D1B8h + DI the index of its own
; offsets at 2315h, 2395h, 2415h, the byte after its brightness): the inner tables
; (2501h, 2521h, 2541h; the third pass 2561h..) and the outer ones (2561h..; the
; second and third passes 25C1h..) give the cell's place. A star with z's high byte
; above both |x|'s and |y|'s (all three negated first for z negative) projects to
; x·256/z and y·256/z (two DIVs), plus [4F21], and [4F2D] + [2F04]; on the screen
; ([4F1D] wide, [4F29] high, rows from CS:71Eh, plus [4F1B]) over a pixel not below
; [4F14] it is drawn in F8h + min([D1B9 + DI] + [E735], 7), its offset hashed into
; the table ((2·offset + 2) and 3FFh, the next word while taken) and appended to the
; new list. Last, the list ends with FFFFh and each pixel of last frame's list above
; [4F14] that is not in the table is set to [4F14].
;
; Here: the same reads and writes in the original's order, through guest memory,
; with the original's registers; offsets wrap at 16 bits as the generated code's.
; Each frame byte written is marked (rt_vram_mark_short, D9) as the generated store
; marks it. More than 511 stars drawn in a frame would fill the table, and the
; original's probe for the next would never end; so would the native's. The
; registers and flags as the original leaves them: AX [22F0]'s high byte and [4F14],
; BX at last frame's list's end, CX SI BP the last star's, DX the last offset it
; drew, erased or kept (else the last star's remainder or 0), DI FFFFh, ES [22F2];
; CMP DI,FFFFh equal (ZF, PF; CF OF SF AF clear).
;
; Declined (d7 = 0) before any write: TF or DF set; DS above 9000h or below
; CS + 1000h (no store meets code); a step other than 1, 2, 4, 8 or 16 (the counters
; would not reach 0 in 16); ES other than A000h, the screen (its window meets no
; code, no list, no DS byte and not the music driver's block); the new list past
; FFFFh at its longest (three passes of (16 / step)^2 stars and the end) or any of
; its words, or last frame's list's first word where [D5EE] empties it, a store the
; generated code hooks for the cell cache (CS:A80Dh..C023h, lower.code_store:
; FLIGHT.OVL+24A4F's cells).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_starfield
	xref	rt_vram_mark_short

	section	.text,code

CELLS_LO	equ	$a80d		; the CS stores lower.code_store hooks
CELLS_HI	equ	$c023

rt_hle_starfield:
	tst.b	G_TF(a6)
	bne	sf_no
	tst.b	G_DF(a6)
	bne	sf_no
	moveq	#0,d7
	move.w	G_DS(a6),d7
	cmp.w	#$9000,d7
	bhi	sf_no
	sub.l	d6,d7
	cmp.l	#$1000,d7
	blt	sf_no
	movem.l	d0-d5/a2/a4/a5,-(sp)
	move.w	($7ffe-$22f0,a3),d7	; the step
	beq	sf_decline
	cmp.w	#16,d7
	bhi	sf_decline
	move.w	d7,d0
	subq.w	#1,d0
	and.w	d7,d0
	bne	sf_decline
	moveq	#16,d0
	divu.w	d7,d0
	mulu.w	d0,d0
	mulu.w	#6,d0			; d0.l: the new list's longest, in bytes
	cmpi.w	#$a000,($7ffe-$22f2,a3)	; ES: the screen
	bne	sf_decline
	moveq	#0,d2
	move.w	($7ffe-$2313,a3),d2	; the new list
	move.w	d2,d3
	add.l	d0,d2			; its terminator's word
	cmp.l	#$fffe,d2
	bhi	sf_decline
	cmp.w	#CELLS_LO,d2
	bcs.s	.new
	cmp.w	#CELLS_HI,d3
	bls	sf_decline
.new:	tst.w	($7ffe-$d5ee,a3)
	beq.s	.old
	move.w	($7ffe-$2311,a3),d3	; last frame's list, emptied
	cmp.w	#CELLS_LO,d3
	bcs.s	.old
	cmp.w	#CELLS_HI,d3
	bls	sf_decline
.old:
	; taken: REP STOSW, 200h words of 0 at DS:35ECh (ES = DS)
	lea	($7fff-$39eb,a3),a0
	move.w	#$ff,d7
.clr:	clr.l	(a0)+
	dbf	d7,.clr
	moveq	#0,d7
	move.w	($7ffe-$22f2,a3),d7	; MOV ES,[22F2]
	move.w	d7,G_ES(a6)
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1
	move.l	d6,d7
	lsl.l	#4,d7
	lea	-$7fff(a6),a0
	suba.l	d7,a0			; a0: CS's base
	move.w	($7ffe-$2311,a3),d0	; MOV AX,[2311]; XCHG [2313],AX
	move.w	($7ffe-$2313,a3),d7
	move.w	d0,($7ffe-$2313,a3)
	move.w	d7,d0
	move.w	d0,($7ffe-$2311,a3)
	move.w	d0,($7ffe-$230f,a3)
	tst.w	($7ffe-$d5ee,a3)
	beq.s	.view
	move.w	($7ffe-$2313,a3),d3	; BX
	move.w	#$7fff,d7
	sub.w	d3,d7
	move.w	#$ffff,(-1,a0,d7.w)	; MOV WORD CS:[BX],FFFFh

	; the view's offset, the high words of the sums
.view:	move.w	#$2ef2,d6
	bsr	sf_axis
	move.w	d7,($7ffe-$2625,a3)
	move.w	d7,($7ffe-$262b,a3)
	move.w	#$2ef4,d6
	bsr	sf_axis
	move.w	d7,($7ffe-$2627,a3)
	move.w	d7,($7ffe-$262d,a3)
	move.w	#$2ef6,d6
	bsr	sf_axis
	move.w	d7,($7ffe-$2629,a3)
	move.w	d7,($7ffe-$262f,a3)

	lea	($7ffe-$2501,a3),a4	; the inner tables
	lea	($7ffe-$2561,a3),a5	; the outer ones
	bsr	sf_pass
	bsr	sf_reset
	lea	($7ffe-$2501,a3),a4
	lea	($7ffe-$25c1,a3),a5
	bsr	sf_pass
	bsr	sf_reset
	lea	($7ffe-$2561,a3),a4
	lea	($7ffe-$25c1,a3),a5
	bsr	sf_pass

	; the list's end; last frame's stars erased
	move.w	($7ffe-$230f,a3),d3	; BX
	move.w	#$7fff,d7
	sub.w	d3,d7
	move.w	#$ffff,(-1,a0,d7.w)	; MOV WORD CS:[BX],FFFFh
	move.b	($7fff-$4f14,a3),d0	; AL
	move.w	($7ffe-$2313,a3),d3	; BX
sf_erase:
	move.w	#$7fff,d7
	sub.w	d3,d7
	move.w	(-1,a0,d7.w),d6		; DI = CS:[BX]
	cmp.w	#$ffff,d6
	beq.s	sf_done
	addq.w	#2,d3
	move.w	#$7fff,d7
	sub.w	d6,d7
	cmp.b	(0,a1,d7.w),d0		; CMP ES:[DI],AL; JBE
	bcc.s	sf_erase
	move.w	d6,d2			; DX = DI
	add.w	d6,d6			; SHL DI,1
.probe:	addq.w	#2,d6
	and.w	#$3ff,d6
	move.w	d6,d7
	neg.w	d7
	tst.w	($7ffe-$35ec,a3,d7.w)
	beq.s	.clear
	cmp.w	($7ffe-$35ec,a3,d7.w),d2
	beq.s	sf_erase		; drawn again this frame
	bra.s	.probe
.clear:	move.w	d2,d6			; DI = DX
	move.w	#$7fff,d7
	sub.w	d6,d7
	move.b	d0,(0,a1,d7.w)		; ES:[DI] = AL
	bsr	sf_mark
	bra.s	sf_erase

sf_done:
	movea.w	d4,a4			; SI
	movea.w	d6,a5			; DI
	eor.w	#$7fff,d5		; BP
	and.l	#$ffff,d0
	and.l	#$ffff,d1
	and.l	#$ffff,d2
	and.l	#$ffff,d3
	move.l	16(sp),d4		; SP
	movea.l	24(sp),a2
	lea	36(sp),sp
	move.b	#4,G_FL+1(a6)		; CMP DI,FFFFh equal: ZF; CF OF SF clear
	clr.b	G_PF(a6)		; the result byte 0: PF
	clr.b	G_AF(a6)
	moveq	#1,d7			; the continuation
	rts

; sf_axis: d6.w the axis's first word's offset (then + 6, + 12): d7.w the high word of
; the three words negated, each times 4000h (NEG; SAR, RCR twice; ADD, ADC). d1 d2 d6
; scratch.
sf_axis:
	moveq	#0,d7
	moveq	#2,d1
.term:	move.w	#$7ffe,d2
	sub.w	d6,d2
	move.w	(0,a3,d2.w),d2
	neg.w	d2
	swap	d2
	clr.w	d2
	asr.l	#2,d2
	add.l	d2,d7
	addq.w	#6,d6
	dbf	d1,.term
	swap	d7
	rts

; sf_reset: between passes, the view's offset back ([2625] = [262B], ...); AX the last.
sf_reset:
	move.w	($7ffe-$262b,a3),d0
	move.w	d0,($7ffe-$2625,a3)
	move.w	($7ffe-$262d,a3),d0
	move.w	d0,($7ffe-$2627,a3)
	move.w	($7ffe-$262f,a3),d0
	move.w	d0,($7ffe-$2629,a3)
	rts

; sf_pass: one pass, a4 the inner tables (word k at -2k, the next table 20h on), a5 the
; outer ones. d0-d7 AX CX DX BX SI BP DI and scratch; a2 scratch.
sf_pass:
	moveq	#$10,d0
	move.w	d0,($7ffe-$2621,a3)
	moveq	#0,d6			; XOR DI,DI
sf_outer:
	moveq	#$10,d0
	move.w	d0,($7ffe-$2623,a3)
sf_inner:
	move.w	($7ffe-$2625,a3),d4	; SI
	move.w	($7ffe-$2627,a3),d5	; BP
	move.w	($7ffe-$2629,a3),d1	; CX
	moveq	#$10,d3
	sub.w	($7ffe-$2623,a3),d3
	add.w	d3,d3			; BX
	move.w	d3,d7
	neg.w	d7
	add.w	(0,a4,d7.w),d4
	add.w	(-$20,a4,d7.w),d5
	add.w	(-$40,a4,d7.w),d1
	move.w	d6,d7
	neg.w	d7
	moveq	#0,d3
	move.b	($7fff-$d1b8,a3,d7.w),d3	; MOV BL,[DI + D1B8]; XOR BH,BH
	add.w	d3,d3
	move.w	d3,d7
	neg.w	d7
	add.w	($7ffe-$2315,a3,d7.w),d4
	add.w	($7ffe-$2395,a3,d7.w),d5
	add.w	($7ffe-$2415,a3,d7.w),d1
	moveq	#0,d2			; XOR DX,DX
	tst.w	d1			; OR CH,CH; JNS
	bpl.s	.front
	neg.w	d1
	neg.w	d5
	neg.w	d4
	bsr	sf_project
	neg.w	d1
	neg.w	d5
	neg.w	d4
	tst.b	d7
	beq	sf_next
	bra.s	sf_plot
.front:	bsr	sf_project
	tst.b	d7
	beq	sf_next

sf_plot:
	add.w	($7ffe-$4f2d,a3),d3
	add.w	($7ffe-$2f04,a3),d3
	bmi	sf_next
	add.w	($7ffe-$4f21,a3),d0
	bmi	sf_next
	cmp.w	($7ffe-$4f1d,a3),d0
	bcc	sf_next
	cmp.w	($7ffe-$4f29,a3),d3
	bcc	sf_next
	add.w	d3,d3
	add.w	#$71e,d3
	move.w	#$7fff,d7
	sub.w	d3,d7
	move.w	(-1,a0,d7.w),d3		; BX = CS:[2·BX + 71Eh]
	add.w	d0,d3
	add.w	($7ffe-$4f1b,a3),d3
	move.b	($7fff-$4f14,a3),d0	; AL
	move.w	#$7fff,d7
	sub.w	d3,d7
	cmp.b	(0,a1,d7.w),d0		; CMP ES:[BX],AL; JB
	bhi.s	sf_next
	move.w	d6,d7
	neg.w	d7
	move.b	($7fff-$d1b9,a3,d7.w),d0
	add.b	($7fff-$e735,a3),d0
	cmp.b	#7,d0
	bls.s	.c
	move.b	#7,d0
.c:	add.b	#$f8,d0
	move.w	#$7fff,d7
	sub.w	d3,d7
	move.b	d0,(0,a1,d7.w)		; ES:[BX] = AL
	move.w	d3,d2			; DX
	bsr	sf_mark
	add.w	d3,d3			; SHL BX,1
.probe:	addq.w	#2,d3
	and.w	#$3ff,d3
	move.w	d3,d7
	neg.w	d7
	tst.w	($7ffe-$35ec,a3,d7.w)
	bne.s	.probe
	move.w	d2,($7ffe-$35ec,a3,d7.w)
	move.w	($7ffe-$230f,a3),d3	; BX = [230F]
	addq.w	#2,($7ffe-$230f,a3)
	move.w	#$7fff,d7
	sub.w	d3,d7
	move.w	d2,(-1,a0,d7.w)		; CS:[BX] = DX

sf_next:
	addq.w	#2,d6			; ADD DI,2
	move.w	($7ffe-$22f0,a3),d0	; AX
	sub.w	d0,($7ffe-$2623,a3)
	bne	sf_inner
	moveq	#$10,d3
	sub.w	($7ffe-$2621,a3),d3
	add.w	d3,d3			; BX
	move.w	d3,d7
	neg.w	d7
	move.w	(0,a5,d7.w),d0
	add.w	($7ffe-$262b,a3),d0
	move.w	d0,($7ffe-$2625,a3)
	move.w	(-$20,a5,d7.w),d0
	add.w	($7ffe-$262d,a3),d0
	move.w	d0,($7ffe-$2627,a3)
	move.w	(-$40,a5,d7.w),d0
	add.w	($7ffe-$262f,a3),d0
	move.w	d0,($7ffe-$2629,a3)
	move.w	($7ffe-$22f0,a3),d0
	sub.w	d0,($7ffe-$2621,a3)
	bne	sf_outer
	rts

; sf_project: SI BP CX (d4 d5 d1) the star, DX 0: d7.b not 0 when z's high byte is above
; |x|'s and |y|'s, then BX y·256/z and AX x·256/z (signed), DX the second remainder;
; BX AX DX as the original leaves them either way. a2 scratch (x negative).
sf_project:
	move.w	d4,d3			; BX = SI
	move.w	d5,d0			; AX = BP
	move.w	d1,d7
	clr.b	d7			; CH:00 (BH < CH: BX below it)
	suba.l	a2,a2
	tst.w	d3
	bpl.s	.x
	neg.w	d3
	addq.l	#1,a2
.x:	cmp.w	d7,d3			; CMP BH,CH; JAE
	bcc.s	.no
	tst.w	d0
	bpl.s	.y
	neg.w	d0
	cmp.w	d7,d0			; CMP AH,CH; JAE
	bcc.s	.no
	bsr.s	sf_div
	neg.w	d0
	bra.s	.xq
.y:	cmp.w	d7,d0
	bcc.s	.no
	bsr.s	sf_div
.xq:	exg	d0,d3			; XCHG BX,AX
	moveq	#0,d2			; XOR DX,DX
	bsr.s	sf_div
	move.l	a2,d7
	beq.s	.ok
	neg.w	d0
.ok:	moveq	#1,d7
	rts
.no:	moveq	#0,d7
	rts

; sf_div: XCHG AH,DL; XCHG AL,AH (DX 0: DX:AX = AX·256); DIV CX (the quotient below
; 100h: AX's high byte below CH).
sf_div:
	and.l	#$ffff,d0
	lsl.l	#8,d0
	divu.w	d1,d0
	move.l	d0,d2
	swap	d2			; DX
	rts

; sf_mark: the frame byte A000h:DX marked (rt_vram_mark_short, D9) as the generated
; store marks it; d6 d7 a0 kept.
sf_mark:
	movem.l	d6/d7/a0,-(sp)
	suba.l	a0,a0
	moveq	#0,d7
	move.w	d2,d7
	moveq	#1,d6
	jsr	rt_vram_mark_short
	movem.l	(sp)+,d6/d7/a0
	rts

sf_decline:
	movem.l	(sp)+,d0-d5/a2/a4/a5
sf_no:	moveq	#0,d7
	rts
