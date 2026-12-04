; Native compute row (annotations/hle.csv kind compute, resume continue; Secret
; Weapons of the Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py),
; on the generated state-block equates. Owner decision 2026-12-04 (docs/design.md,
; "P8 hand natives"): FLIGHT's file loader's byte loop, P8 step 18's loading in
; hyperspace.
;
; rt_hle_getc_loop: FLIGHT.OVL+30FE5, the loop head of the loader at +30EF8 that
; reads a block of its file a byte at a time, to its endpoints: +30FF7 (the PUSH of
; the stream before the C library's getc, XWING.EXE 0141:1260, when getc must refill
; its buffer: the refill and its INT 21h stay generated) and +3101C (the block done).
;
; The loop, with BP the loader's frame: AX:DX = the dword count [BP-4]; [BP-4] -= 1
; (SUB, SBB); OR DX,AX; JE +3101C; else getc([D84C]) (its fast path: DEC WORD
; [stream+2]; JS refill; INC WORD [stream]; AL = the byte before the new pointer,
; AH = 0); SI = AX, shifted right twice (SAR) when DI is not 0; LES BX,[DC80]; ES:[BX]
; = AL; INC WORD [DC80]; JMP the head.
;
; Here: n = the count or the bytes getc holds, the fewer (none when the count is 0 or
; getc must refill), copied at once from the stream's buffer, shifted as the loop
; shifts them; the stream's pointer and count, [DC80] and the loop's count as the
; original leaves them after n passes and the head that follows; the registers and
; flags it leaves at the endpoint (AX the count's low word, DX its high word OR the
; low, flags of that OR; after a pass BX the last store's offset, ES [DC82], SI the
; last byte); and after a pass the words getc's call leaves below SP: the stream, CS,
; the return IP and BP.
;
; Declined (d7 = 0) before any write: TF set; DS above 9000h; SS other than DS; SP
; other than BP - 20h or BP below 28h. With a pass to make: the stream's four bytes
; past FFFFh, the source or the destination wrapping its segment; ES ([DC82]) below
; 32D4h, or above 9000h and below D001h (the generated store's plain path, no code,
; cells or screen, or its EMS path: from D001h the destination through the EMS guard,
; rt_ems_es, once for the run); any two of the window SS:[BP-28h, BP) (the loop's count and the call's
; words), [D84C..D84D], [DC80..DC83], the stream's four bytes, the source bytes and
; the destination bytes meeting; the destination meeting the music driver's DOS
; memory block (from DRVSEG, its MCB's size; no valid MCB: declined): the IRQ0
; footprint's class G, the row's excludes, whose handler accesses stay in that block
; (owner decision 2026-11-28).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_getc_loop
	xref	rt_ems_es

GL_REFILL	equ	1		; +30FF7: PUSH WORD [D84C], getc refills
GL_DONE		equ	2		; +3101C: the block done
GL_RET		equ	$25e0		; getc's return IP (+31000)
GL_STREAM	equ	$d84c		; the stream's FILE
GL_DEST		equ	$dc80		; the destination's far pointer
GL_ES_LO	equ	$32d4		; the generated store's plain path: ES from here
GL_ES_HI	equ	$9000		; to here
GL_ES_EMS	equ	$d001		; from here through the EMS guard
GL_RANGES	equ	6		; the window, [D84C], [DC80], the stream, source, destination

	section	.text,code

rt_hle_getc_loop:
	tst.b	G_TF(a6)
	bne	gl_no
	moveq	#0,d7
	move.w	G_DS(a6),d7
	cmp.w	#$9000,d7
	bhi	gl_no
	cmp.w	G_SS(a6),d7
	bne	gl_no
	movem.l	d0-d5/a4,-(sp)
	lsl.l	#4,d7
	move.l	d7,gl_ds		; DS * 16
	move.l	d6,gl_cs
	moveq	#0,d0
	move.w	d5,d0
	eor.w	#$7fff,d0		; BP
	moveq	#0,d1
	move.w	d4,d1
	eor.w	#$7fff,d1		; SP
	move.l	d0,d7
	sub.l	d1,d7
	cmp.l	#$20,d7
	bne	gl_decline
	cmp.l	#$28,d0
	bcs	gl_decline
	move.w	d0,gl_bp
	lea	(-1,a2,d5.w),a0		; the frame: the word at BP-k is (k,a0)
	move.w	(2,a0),d2		; the count C, [BP-2]:[BP-4]
	swap	d2
	move.w	(4,a0),d2
	moveq	#0,d3			; n
	tst.l	d2
	beq	gl_head			; C = 0: the head, then the block done
	moveq	#0,d4
	move.w	($7ffe-GL_STREAM,a3),d4	; the stream
	move.w	#$7ffc,d7
	sub.w	d4,d7
	move.w	(0,a3,d7.w),d1		; its count
	move.w	d1,d7
	subq.w	#1,d7
	bmi	gl_head			; getc refills: the head, then +30FF7
	moveq	#0,d3
	move.w	d1,d3			; 1..8000h
	cmp.l	d2,d3
	bls.s	.n
	move.l	d2,d3			; n = min(C, its count)
.n:	move.l	d4,gl_fp
	move.w	d1,gl_cnt
	; -- the ranges (DS offsets, then linear), each [start, end)
	cmp.l	#$fffc,d4
	bhi	gl_decline		; the stream's bytes past FFFFh
	lea	gl_tab,a0
	moveq	#0,d7
	move.w	d0,d7
	sub.l	#$28,d7
	move.l	d7,(a0)+		; the window SS:[BP-28h, BP)
	move.l	d0,(a0)+
	move.l	#GL_STREAM,(a0)+
	move.l	#GL_STREAM+2,(a0)+
	move.l	#GL_DEST,(a0)+
	move.l	#GL_DEST+4,(a0)+
	move.l	d4,(a0)+		; the stream's pointer and count
	move.l	d4,d7
	addq.l	#4,d7
	move.l	d7,(a0)+
	move.w	#$7ffe,d7
	sub.w	d4,d7
	moveq	#0,d5
	move.w	(0,a3,d7.w),d5		; the stream's pointer: the source
	move.w	d5,gl_ptr
	move.l	d5,(a0)+
	add.l	d3,d5
	cmp.l	#$10000,d5
	bhi	gl_decline		; the source wraps
	move.l	d5,(a0)+
	lea	gl_tab,a0
	moveq	#GL_RANGES-2,d7
.lin:	move.l	gl_ds,d5		; to linear
	add.l	d5,(a0)+
	add.l	d5,(a0)+
	dbra	d7,.lin
	moveq	#0,d5
	move.w	($7ffe-(GL_DEST+2),a3),d5	; ES = [DC82]
	cmp.w	#GL_ES_LO,d5
	bcs	gl_decline
	cmp.w	#GL_ES_HI,d5
	bls.s	.es
	cmp.w	#GL_ES_EMS,d5
	bcs	gl_decline		; the screen's windows and the rest below the frame's
.es:	move.w	d5,gl_es
	lsl.l	#4,d5
	moveq	#0,d7
	move.w	($7ffe-GL_DEST,a3),d7	; BX = [DC80]
	move.w	d7,gl_off
	add.l	d7,d5
	move.l	d5,(a0)+		; the destination
	add.l	d3,d7
	cmp.l	#$10000,d7
	bhi	gl_decline		; the destination wraps
	add.l	d3,d5
	move.l	d5,(a0)+
	; any two meeting: declined
	lea	gl_tab,a0
	moveq	#GL_RANGES-2,d6
.i:	movem.l	(a0)+,d4/d5		; [s, e)
	move.l	a0,a4
	move.w	d6,d7
.j:	cmp.l	(a4),d5			; e <= s': apart
	bls.s	.k
	cmp.l	4(a4),d4		; s >= e': apart
	bcs	gl_decline
.k:	addq.l	#8,a4
	dbra	d7,.j
	dbra	d6,.i
	; the destination [d4, d5) against the driver's block (class G, owner decision
	; 2026-11-28): its MCB at DRVSEG - 1
	movem.l	gl_tab+40,d4/d5		; the destination (the loop left the source's)
	movea.l	a6,a0
	suba.l	#(DRVSEG-1)*16,a0
	cmp.b	#'M',(a0)
	beq.s	.mcb
	cmp.b	#'Z',(a0)
	bne	gl_decline
.mcb:	moveq	#0,d7
	move.w	-4(a0),d7		; the block's paragraphs (the MCB's word at 3)
	lsl.l	#4,d7
	add.l	#DRVSEG*16,d7		; its end
	cmp.l	d7,d4
	bcc.s	.g			; the destination starts at or past its end
	cmp.l	#DRVSEG*16,d5
	bhi	gl_decline		; and ends past its start: they meet

.g:	; -- every check passed: the original's writes from here. The copy: n bytes,
	; guest byte L at TOP - L, so up the guest's addresses is down the host's
	movea.l	a6,a0
	move.l	gl_tab+32,d7		; the source's linear start
	suba.l	d7,a0
	addq.l	#1,a0
	movea.l	a6,a1
	move.l	gl_tab+40,d7		; the destination's
	suba.l	d7,a1
	addq.l	#1,a1
	cmpi.w	#GL_ES_EMS,gl_es
	bcs.s	.plain
	move.w	gl_es,G_ES(a6)		; in the EMS frame: the guard, once for the run
	moveq	#0,d7
	move.w	gl_es,d7
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1			; the plain base: the guard's when the frame is live
	moveq	#0,d7
	move.w	gl_off,d7
	move.l	d3,d6
	jsr	rt_ems_es		; a1: the base for these bytes
	move.l	#$8000,d7
	moveq	#0,d6
	move.w	gl_off,d6
	sub.l	d6,d7
	adda.l	d7,a1			; past ES:[BX], for the predecrement
.plain:
	move.l	d3,d7
	subq.l	#1,d7			; n - 1 (below 8000h)
	move.w	a5,d6			; DI
	beq.s	.copy
.shift:	move.b	-(a0),d6
	lsr.b	#2,d6			; SAR SI,1 twice of a byte AH = 0 holds
	move.b	d6,-(a1)
	dbra	d7,.shift
	bra.s	.done
.copy:	move.b	-(a0),d6
	move.b	d6,-(a1)
	dbra	d7,.copy
.done:	moveq	#0,d6
	move.b	(a1),d6			; the last byte stored: SI
	move.w	d6,gl_si
	; the stream: pointer + n, count - n; [DC80] + n
	move.l	gl_fp,d4
	move.w	#$7ffe,d7
	sub.w	d4,d7
	add.w	d3,(0,a3,d7.w)
	move.w	#$7ffc,d7
	sub.w	d4,d7
	sub.w	d3,(0,a3,d7.w)
	add.w	d3,($7ffe-GL_DEST,a3)
	; the words getc's call leaves below SP (SP = BP - 20h): the stream, CS, IP, BP
	lea	(-1,a2),a0
	move.w	gl_bp,d7
	eor.w	#$7fff,d7
	lea	(0,a0,d7.w),a0		; the word at BP-k is (k,a0)
	move.w	d4,($22,a0)
	move.w	gl_cs+2,($24,a0)
	move.w	#GL_RET,($26,a0)
	move.w	gl_bp,($28,a0)
	move.w	gl_es,d6
	move.w	d6,G_ES(a6)

gl_head:
	; the head after n passes: AX:DX = C - n, [BP-4] = C - n - 1, OR DX,AX
	sub.l	d3,d2
	move.l	d2,d6			; C - n
	subq.l	#1,d2
	lea	(-1,a2),a0
	move.w	gl_bp,d7
	eor.w	#$7fff,d7
	lea	(0,a0,d7.w),a0
	move.w	d2,(4,a0)
	swap	d2
	move.w	d2,(2,a0)
	move.l	d3,d7			; n
	movem.l	(sp)+,d0-d5/a4
	move.w	d6,d0			; AX
	swap	d6
	move.w	d6,d2			; DX
	or.w	d0,d2			; OR DX,AX: CF OF 0, ZF SF; AF undefined
	move.w	ccr,d6
	move.b	d6,G_FL+1(a6)
	move.b	d2,G_PF(a6)
	tst.l	d7
	beq.s	.end			; no pass: BX, ES, SI as at the entry
	move.w	gl_off,d3
	add.w	d7,d3
	subq.w	#1,d3			; BX: the last store's offset
	move.w	gl_si,d6
	movea.w	d6,a4			; SI
	moveq	#0,d6
	move.w	gl_es,d6
	lsl.l	#4,d6
	lea	-$7fff(a6),a1
	suba.l	d6,a1
.end:	tst.w	d2
	beq.s	.blk
	moveq	#GL_REFILL,d7
	rts
.blk:	moveq	#GL_DONE,d7
	rts

gl_decline:
	movem.l	(sp)+,d0-d5/a4
gl_no:	moveq	#0,d7
	rts

	section	.bss,bss
	even
gl_tab:		ds.l	2*GL_RANGES	; window, [D84C], [DC80], stream, source, destination
gl_ds:		ds.l	1
gl_cs:		ds.l	1
gl_fp:		ds.l	1
gl_bp:		ds.w	1
gl_cnt:		ds.w	1
gl_ptr:		ds.w	1
gl_off:		ds.w	1
gl_es:		ds.w	1
gl_si:		ds.w	1
