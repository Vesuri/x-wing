; Native compute row (annotations/hle.csv kind compute; Secret Weapons of the
; Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py), on the
; generated state-block equates. Owner decision 2026-11-25 (docs/design.md, "P8 hand
; natives"): FLIGHT's coverage scan.
;
; rt_hle_coverage_scan: FLIGHT.OVL+233B2 to its RET at +235FD (resume 3; the RETs at
; +233B9 and +2342A are 1 and 2). The routine takes the next of 77h slots ([2D6A]),
; widens the rectangle at 4F0Ah..4F11h by 2 each way and clips it to the screen
; ([4F1D] wide, [4F29] high, y flipped from [4F2B]): x0 4F0Ah, y0 4F0Ch, width
; 4F0Eh, rows 4F10h. The slot gets its tables (4764h, 48E4h, 47E4h and the three
; dwords at D7F6h shifted right 5 at 4464h, 4564h, 4664h), [2DBC] the slot + 80h and
; [2DBE] [2B0B]'s low byte. Then per row (BP twice the row; the first row's offset
; in the buffer at [4F15] from the table at CS:AA40h, each next one the last plus
; [4F1D], the table not read again) the bytes below 40h in [x0, x0 +
; width) are runs: each byte is remapped through the table at DS:4EFAh, and each
; run's start and end go to the row's list (its head at [D016h + BP], blocks of 80h
; bytes from [2DBA] in the segment at [CEE0]) as a 3-byte record: the x's low bit
; over [2DBE], the x halved, [2DBC].
;
; Here: the same reads and writes in the original's order, through guest memory
; (the remap table holds the rectangle's words at 4F0Ah..4F13h, which the routine
; rewrites as it goes), with the original's registers; offsets wrap at 16 bits as
; the generated code's. The registers and flags as the original leaves them at its
; last RET: CX 0, DI [4F12] + [4F1D], BP twice the row past the last, ES [4F15];
; DEC WORD [4F10] reaching 0 after ADD BP,2 (ZF, PF; CF SF OF AF clear).
;
; Declined (d7 = 0) before any write: TF or DF set; DS other than SS, above 9000h or
; below CS + 1000h; [2D6A] 77h or above (the first RET); a clipped rectangle empty
; (the second); the rows past 17F4h (BP's offsets D016h + BP and AA40h + BP would
; wrap); the buffer's or the lists' segment above 9000h or below CS + 1000h (no
; store meets code, the screen or the EMS frame), or its 64K bytes meeting DS:4F10h
; to 4F16h (the row counter and the buffer's segment) or DS:CEE0h (the lists'
; segment): the native holds the two segments' bases and counts the rows the
; original counts; or meeting the music driver's DOS memory block (from DRVSEG, its
; MCB's size; no valid MCB: declined): the IRQ0 footprint's class G, the row's
; excludes (owner decision 2026-11-27), whose handler accesses stay in that block
; (owner decision 2026-11-28).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_coverage_scan

	section	.text,code

rt_hle_coverage_scan:
	tst.b	G_TF(a6)
	bne	cv_no
	tst.b	G_DF(a6)
	bne	cv_no
	moveq	#0,d7
	move.w	G_DS(a6),d7
	cmp.w	G_SS(a6),d7
	bne	cv_no
	cmp.w	#$9000,d7
	bhi	cv_no
	sub.l	d6,d7
	cmp.l	#$1000,d7
	blt	cv_no
	cmpi.w	#$77,($7ffe-$2d6a,a3)	; CMP [2D6A],77h; JB
	bcc	cv_no
	movem.l	d0-d5/a4/a5,-(sp)

	; the rectangle, clipped as +233BA..+2342B computes it
	move.w	($7ffe-$4f1d,a3),d4	; the width
	move.w	($7ffe-$4f0a,a3),d0
	subq.w	#2,d0			; x0
	cmp.w	d4,d0
	bge	cv_decline
	tst.w	d0
	bpl.s	.x0
	moveq	#0,d0
.x0:	move.w	($7ffe-$4f0e,a3),d1
	addq.w	#2,d1			; x1
	bmi	cv_decline
	cmp.w	d4,d1
	blt.s	.x1
	move.w	d4,d1
.x1:	sub.w	d0,d1			; the width
	bls	cv_decline
	move.w	($7ffe-$4f29,a3),d4	; the height
	move.w	($7ffe-$4f2b,a3),d2
	sub.w	($7ffe-$4f0c,a3),d2
	subq.w	#2,d2			; y0
	cmp.w	d4,d2
	bge	cv_decline
	tst.w	d2
	bpl.s	.y0
	moveq	#0,d2
.y0:	move.w	($7ffe-$4f2b,a3),d3
	sub.w	($7ffe-$4f10,a3),d3
	addq.w	#2,d3			; y1
	bmi	cv_decline
	cmp.w	d4,d3
	blt.s	.y1
	move.w	d4,d3
.y1:	sub.w	d2,d3			; the rows
	bls	cv_decline
	moveq	#0,d7
	move.w	d2,d7
	moveq	#0,d4
	move.w	d3,d4
	add.l	d4,d7
	cmp.l	#$17f4,d7
	bhi	cv_decline

	; the buffer's and the lists' segments
	moveq	#0,d7
	move.w	($7ffe-$4f15,a3),d7
	bsr	cv_segment
	bne	cv_decline
	moveq	#0,d7
	move.w	($7ffe-$cee0,a3),d7
	bsr	cv_segment
	bne	cv_decline

	; taken: the rectangle's words, the slot
	move.w	d0,($7ffe-$4f0a,a3)
	move.w	d2,($7ffe-$4f0c,a3)
	move.w	d1,($7ffe-$4f0e,a3)
	move.w	d3,($7ffe-$4f10,a3)
	move.w	d2,d5
	add.w	d5,d5			; BP = y0 * 2
	move.w	($7ffe-$2d6a,a3),d3	; BX: the slot
	addq.w	#1,($7ffe-$2d6a,a3)
	move.w	d3,d4
	neg.w	d4
	clr.b	($7fff-$4764,a3,d4.w)
	move.b	($7fff-$2aef,a3),($7fff-$48e4,a3,d4.w)
	add.w	d4,d4
	move.w	($7ffe-$2b07,a3),($7ffe-$47e4,a3,d4.w)
	move.l	($7ffc-$d7f6,a3),d7
	asr.l	#5,d7
	move.w	d7,($7ffe-$4464,a3,d4.w)
	move.l	($7ffc-$d7fa,a3),d7
	asr.l	#5,d7
	move.w	d7,($7ffe-$4564,a3,d4.w)
	move.l	($7ffc-$d7fe,a3),d7
	asr.l	#5,d7
	move.w	d7,($7ffe-$4664,a3,d4.w)
	swap	d7
	move.w	d7,d2			; DX
	add.w	#$80,d3
	move.b	d3,($7fff-$2dbc,a3)
	move.w	($7ffe-$2b0b,a3),d0	; AX
	move.b	d0,($7fff-$2dbe,a3)
	moveq	#0,d7
	move.w	($7ffe-$4f15,a3),d7	; ES = [4F15]
	move.w	d7,G_ES(a6)
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1			; a1: the buffer's base
	moveq	#0,d7
	move.w	($7ffe-$cee0,a3),d7
	lsl.l	#4,d7
	lea	-$7fff(a6),a0
	suba.l	d7,a0			; a0: the lists' base
	move.l	d6,d7
	lsl.l	#4,d7
	move.w	a4,d6			; d6: SI
	lea	-$7fff(a6),a4
	suba.l	d7,a4			; a4: CS's base
	lea	($7fff-$4efa,a3),a5	; a5: the remap table (byte b at -b)

	move.w	d5,d7
	add.w	#$aa40,d7
	eor.w	#$7fff,d7
	move.w	(-1,a4,d7.w),d7		; DI = CS:[AA40 + BP], the first row's only
cv_row:
	move.w	d7,($7ffe-$4f12,a3)
	add.w	($7ffe-$4f0a,a3),d7
	eor.w	#$7fff,d7		; d7: DI xor 7FFFh
	move.w	($7ffe-$4f0e,a3),d1	; CX
cv_scan0:
	move.b	#$40,d0			; AL
cv_scan:
	cmpi.b	#$40,(0,a1,d7.w)	; SCASB; JA
	bcs.s	cv_found
	subq.w	#1,d7
	subq.w	#1,d1			; LOOP
	bne.s	cv_scan
	bra.s	cv_rowend
cv_found:
	move.w	d7,d2
	eor.w	#$7fff,d2
	sub.w	($7ffe-$4f12,a3),d2
	ror.w	#1,d2
	ror.w	#8,d2			; ROR DX,1; XCHG DH,DL
	bsr	cv_record
	andi.w	#$00ff,d3		; XOR BH,BH
	move.b	(0,a1,d7.w),d3
cv_remap:
	move.w	d3,d4
	neg.w	d4
	move.b	(0,a5,d4.w),d0		; AL = [4EFA + BX]
	move.b	d0,(0,a1,d7.w)		; STOSB
	subq.w	#1,d7
	subq.w	#1,d1			; DEC CX; JE
	beq.s	cv_end
	move.b	(0,a1,d7.w),d3
	cmpi.b	#$40,d3
	bcs.s	cv_remap
cv_end:
	move.w	d7,d2
	eor.w	#$7fff,d2
	sub.w	($7ffe-$4f12,a3),d2
	ror.w	#1,d2
	ror.w	#8,d2
	bsr	cv_record
	tst.w	d1
	bne.s	cv_scan0
cv_rowend:
	move.w	($7ffe-$4f12,a3),d7
	add.w	($7ffe-$4f1d,a3),d7	; DI
	addq.w	#2,d5			; ADD BP,2
	subq.w	#1,($7ffe-$4f10,a3)	; DEC WORD [4F10]
	bne	cv_row

	move.b	#4,G_FL+1(a6)		; ZF (CF clear: BP ends at 2FE8h at most)
	clr.b	G_PF(a6)		; the result byte 0: PF
	clr.b	G_AF(a6)
	movea.w	d6,a4			; SI
	movea.w	d7,a5			; DI
	eor.w	#$7fff,d5		; BP
	and.l	#$ffff,d0
	moveq	#0,d1			; CX
	and.l	#$ffff,d2
	and.l	#$ffff,d3
	move.l	16(sp),d4		; SP
	lea	32(sp),sp
	moveq	#3,d7			; the RET at +235FD
	rts

; cv_record: +234EA..+2354F (and +23574..+235DB): DX the position, BP the row; a
; record appended to the row's list. SI, DX and (a new block) BX as the original
; leaves them; d4 scratch.
cv_record:
	move.w	d5,d4
	add.w	#$d016,d4
	eor.w	#$7fff,d4
	move.w	(-1,a3,d4.w),d6		; SI = [BP + D016]
	bne.s	.chain
	move.w	($7ffe-$2dba,a3),d6
	move.w	d6,(-1,a3,d4.w)		; the head (SS = DS)
	cmp.w	#$9720,d6
	beq.s	.z
	add.w	#$80,($7ffe-$2dba,a3)
.z:	move.w	d6,d4
	eor.w	#$7fff,d4
	clr.w	(-1,a0,d4.w)
.chain:
	move.w	d6,d4
	eor.w	#$7fff,d4
	cmpi.w	#$7e,(-1,a0,d4.w)
	bcs.s	.add
	beq.s	.full
	move.w	(-1,a0,d4.w),d6		; the next block
	bra.s	.chain
.full:	move.w	($7ffe-$2dba,a3),d3	; BX: a new block
	move.w	d3,(-1,a0,d4.w)
	cmp.w	#$9720,d3
	beq.s	.f
	add.w	#$80,($7ffe-$2dba,a3)
.f:	move.w	d3,d6
	move.w	d6,d4
	eor.w	#$7fff,d4
	clr.w	(-1,a0,d4.w)
.add:	addq.b	#3,(0,a0,d4.w)
	add.w	(-1,a0,d4.w),d6		; SI += ES:[SI]
	and.b	#$80,d2
	or.b	($7fff-$2dbe,a3),d2
	move.w	d6,d4
	eor.w	#$7fff,d4
	addq.w	#1,d4
	move.w	d2,(-1,a0,d4.w)		; ES:[SI - 1] = DX
	move.b	($7fff-$2dbc,a3),d2	; DL
	subq.w	#2,d4
	move.b	d2,(0,a0,d4.w)		; ES:[SI + 1] = DL
	rts

; cv_segment: d7.l a segment the native stores through; d6.l CS. NE: not one it
; takes (see the header). d4 scratch.
cv_segment:
	cmp.l	#$9000,d7
	bhi.s	.bad
	move.l	d7,d4
	sub.l	d6,d4
	cmp.l	#$1000,d4
	blt.s	.bad
	lsl.l	#4,d7			; its first byte; its last at + 10000h (a word at FFFFh)
	moveq	#0,d4
	move.w	G_DS(a6),d4
	lsl.l	#4,d4
	sub.l	d7,d4
	add.l	#$4f10+6,d4		; DS:4F10h..4F16h at -6..+10000h from it: below 10007h
	cmp.l	#$10007,d4
	bcs.s	.bad
	add.l	#$cee0+1-($4f10+6),d4	; DS:CEE0h..CEE1h at -1..+10000h
	cmp.l	#$10002,d4
	bcs.s	.bad
	movea.l	a6,a0			; the driver's memory block (class G, owner
	suba.l	#(DRVSEG-1)*16,a0	; decision 2026-11-28): its MCB at DRVSEG - 1
	cmp.b	#'M',(a0)
	beq.s	.mcb
	cmp.b	#'Z',(a0)
	bne.s	.bad
.mcb:	moveq	#0,d4
	move.w	-4(a0),d4		; the block's paragraphs (the MCB's word at 3)
	lsl.l	#4,d4			; [g, g + size): the window [s, s + 10001h) apart
	sub.l	#DRVSEG*16,d7		; s - g
	cmp.l	d4,d7
	bge.s	.ok
	cmp.l	#-$10001,d7
	bgt.s	.bad
.ok:	moveq	#0,d7
	rts
.bad:	moveq	#1,d7
	rts

cv_decline:
	movem.l	(sp)+,d0-d5/a4/a5
cv_no:	moveq	#0,d7
	rts
