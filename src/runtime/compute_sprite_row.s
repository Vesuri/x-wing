; Native compute row (annotations/hle.csv kind compute, resume continue, an exit;
; Secret Weapons of the Luftwaffe's docs/native-compute.md contract, its "Code
; writes and the cell walk" included; tools/compute_oracle.py), on the generated
; state-block equates. Owner decision 2026-11-25 (docs/design.md, "P8 hand
; natives"): FLIGHT's scaled sprite draw. Adapted from Secret Weapons of the
; Luftwaffe's src/runtime/compute_sprite.s (rt_hle_sprite_row, the same engine's
; sprite row; commit pinned in manifest/references.tsv).
;
; rt_hle_sprite_row: FLIGHT.OVL+2368E..+2386A, one source row of +235FE's scaled
; sprite, to the row's tail at +2386D. The packet loop reads the row's CX packet
; bytes (ES:DI, DI stepping by [4978h]): each a colour index (bits 4-7, halved and
; doubled into the span list's two bytes) and a width index (bits 0-3) whose
; fixed-point widths (DS:575Eh, 585Eh) step the span's end (DX, [4987h] its
; fraction); the span list at DS:49DAh is the first end, then four bytes a span.
; A row inside the bounds ([4ADAh], [4ADCh]) is drawn by the walk loop
; (+2376C..+23798): per span its end's cell (the table at [4AF8h], plus [49BAh])
; gets a RET, the row's segment (CS:[B032h] or CS:[B036h], BX CS:[B034h] or
; CS:[B038h], by [5712h] and [570Ah]) is popped into DS and the self-modified
; cell run (+24A4F.., D16) is called at the span's start: it stores AL into the
; row. A span of colour [497Ch] is skipped. A row outside the bounds is drawn by the
; clipped loop (+237CF..+2386A, cl_loop below): the spans clamped to the bounds.
;
; Here: the packet bytes are read through the EMS guard (rt_ems_es) once for the
; row's CX bytes and walked by a host pointer; the span end's fraction ([4987h]) and
; the packet count ([499Ah]) are held in registers and stored once after the loop
; (packet bytes meeting them are declined). The walk loop: a span whose cells from
; DX to the RET's cell are all MOV [BX+w],AL, in a row segment 32D4h..9000h, is
; stored from the cells' guest bytes (sr_cells; docs/design.md "A native's cell runs
; from their bytes"); any other span takes the RET plant and restore through the cell cache's store bookkeeping
; (lower.code_store, inline; smc_walk_wb otherwise), the row's segment popped as
; lower.putseg loads it (smc_expose for a window reaching the cells, rt_vram_ds
; for one meeting the screen, rt_ems_seg in the EMS frame) and DS restored, and
; the generated cell walk called with the guest return 7F62h pushed; a return
; elsewhere goes to rt_ret_mismatch as the generated return check does. A span
; start outside the cells or DF set resumes at the loop head +2376C (the
; generated call dispatches), in the clipped loop at its head +237CF (the exit).
;
; Declined (d7 = 0) before any guard call or write: DS above 9000h or below
; CS + 1000h (its window reaches no code: no store meets the cells or the RET
; the walk executes), CX above 2D89h (the span list ends below 10000h), and, for
; a row the packet loop reads (CX not 0), DI stepping other than by 1 or -1, the
; packet bytes wrapping at FFFFh, or, outside the EMS frame, meeting DS:4987h..499Bh.
; A decline after the guard call changes no guest state (the guard only brings frame
; pages up to date): none follows it.
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.
;
; Resume ids (compute.resume_dispatch: endpoints, then root loop heads):

	include	"equates.i"

	xref	smc_walk
	xref	smc_walk_wb
	xref	smc_walk_plant
	xref	smc_walk_cov
	xref	smc_expose
	xref	rt_ems_es
	xref	rt_ems_seg
	xref	rt_vram_ds
	xref	rt_ret_mismatch

SR_CLIPPED	equ	1		; +237CF: the clipped row (the exit)
SR_TAIL		equ	2		; +2386D: the row's tail (the continuation)
SR_WALK		equ	4		; +2376C: the walk loop head
RET_IPC		equ	$8025		; +23855: the clipped loop's cell call's return
CSW		equ	LOADSEG+$200e	; FLIGHT.OVL's code segment here
RET_IP		equ	$7f62		; +23792: the cell call's return

; CELLRUN ret,push,next: sr_cells' body for a span whose call returns to the guest IP
; `ret`, then PUSH DS when `push` is 1 (its word where the RET popped the return),
; else SP past the popped return; then on to `next`.
CELLRUN	macro
	move.l	d7,d5			; the segment's base
	lsl.l	#4,d5
	lea	-$7fff(a6),a3
	suba.l	d5,a3
	swap	d7			; d7: the segment high, 7FFFh - BX low
	move.w	#$7fff,d7
	sub.w	d3,d7
	movea.l	8(sp),a0		; AH: CS:[DI]
	move.w	#$7fff,d5
	sub.w	a5,d5
	rol.w	#8,d0
	move.b	(a0,d5.w),d0
	rol.w	#8,d0
	move.w	#$8000,d5		; a0: past DX's cell (its bytes descend from -1)
	sub.w	d2,d5
	adda.w	d5,a0
	move.w	#\1,-1(a2,d4.w)	; CALL DX
	lsr.w	#2,d6
	bra.s	sr_cell0\@
sr_cell\@:
	move.l	-(a0),d5		; the operand word high, 88h 87h low
	cmp.w	#$8788,d5
	bne	sr_back
	swap	d5
	sub.w	d7,d5
	neg.w	d5
	move.b	d0,(a3,d5.w)		; MOV [BX+w],AL
sr_cell0\@:
	dbra	d6,sr_cell\@
	cmp.w	#\1,-1(a2,d4.w)	; RET
	bne	sr_back
	ifne	\2
	swap	d7			; PUSH DS
	move.w	d7,-1(a2,d4.w)
	endc
	ifeq	\2
	subq.w	#2,d4			; the RET's pop (no PUSH DS)
	endc
	movea.l	(4,sp),a3		; MOV DS,BP
	move.w	(sp),d5
	bra	\3
	endm

	section	.text,code

	xdef	rt_hle_sprite_row
rt_hle_sprite_row:
	moveq	#0,d7
	move.w	G_DS(a6),d7
	cmp.w	#$9000,d7
	bhi	sr_decline
	sub.l	d6,d7
	cmp.l	#$1000,d7
	blt	sr_decline
	cmp.w	#$2d89,d1
	bhi	sr_decline
	tst.w	d1			; OR CX,CX; JNE; JMP 803D
	beq	sr_tail
	move.l	d6,-(sp)		; CS
	moveq	#0,d7			; the packet bytes: [lo, lo + CX)
	move.w	a5,d7
	moveq	#0,d6
	move.w	d1,d6
	cmp.w	#1,($7ffe-$4978,a3)
	beq	.up
	cmp.w	#-1,($7ffe-$4978,a3)
	bne	sr_decline4
	sub.l	d6,d7			; DI - CX + 1
	addq.l	#1,d7
	bmi	sr_decline4
	bra	.range
.up:	add.l	d7,d6
	cmp.l	#$10000,d6
	bhi	sr_decline4
	moveq	#0,d6
	move.w	d1,d6
.range:	cmpi.w	#$d001,G_ES(a6)
	bcs	.plain
	jsr	rt_ems_es		; a1: the base for these bytes
	bra	.read
.plain:	movea.l	d7,a0			; the packet bytes meeting [4987]..[499B], which
	moveq	#0,d7			; the loop holds in registers: declined
	move.w	G_ES(a6),d7
	lsl.l	#4,d7
	adda.l	d7,a0			; their first byte, linear
	moveq	#0,d6
	move.w	G_DS(a6),d6
	lsl.l	#4,d6
	add.l	#$4987,d6
	cmpa.l	d6,a0
	bcs.s	.below
	add.l	#$499c-$4987,d6
	cmpa.l	d6,a0
	bcs	sr_decline4
	bra.s	.apart
.below:	moveq	#0,d7
	move.w	d1,d7
	add.l	a0,d7
	cmp.l	d6,d7
	bhi	sr_decline4
.apart:	moveq	#0,d7
	move.w	G_ES(a6),d7
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1
.read:	move.w	d1,($7ffe-$4998,a3)	; MOV [4998],CX
	tst.w	($7ffe-$4adc,a3)	; TEST [4ADC],FFFF; JNS
	bmi	sr_tail4
	move.w	($7ffe-$4985,a3),d2	; MOV DX,[4985]
	moveq	#0,d5			; [4987]: the span end's fraction, in d5
	tst.w	d0			; OR AX,AX; JE
	beq	sr_spans
	subq.w	#1,d0			; DEC AX; MOV SI,AX; SHL SI,1
	move.w	d0,d7
	add.w	d7,d7
	movea.w	d7,a4
	move.w	#$7fff-$575e,d7		; MOV AX,[SI+575E]
	sub.w	a4,d7
	move.w	-1(a3,d7.w),d0
	move.w	#$7fff-$585e,d7
	sub.w	a4,d7
	add.w	d0,d5			; ADD [4987],AX
	move.w	-1(a3,d7.w),d6		; ADC DX,[SI+585E]
	addx.w	d6,d2
sr_spans:
	move.w	d2,($7ffe-$49da,a3)	; MOV SI,49DA; MOV [SI],DX; ADD SI,2
	move.w	($7ffe-$4998,a3),d7	; MOV AX,[4998]; MOV [499A],AX: d7 counts
	addq.w	#2,d4			; PUSH BX
	move.w	d3,-1(a2,d4.w)
	move.w	#$7fff,d6		; a4: ES:DI, stepped by a5 (DI's step negated:
	sub.w	a5,d6			; host bytes descend)
	lea	(a1,d6.w),a4
	movea.w	($7ffe-$4978,a3),a5
	lea	($7fff-$49dc,a3),a0	; DS:SI
; Per packet byte b the two values that depend on it alone come from tables: sr_colours
; the span's colour bytes [SI+1] = (b >> 3) & 1Eh and [SI] = that >> 1 as the word stored
; at -1(a0) (host bytes descend), sr_widths BP's form ((b & 0Fh) * 2) xor 7FFFh.
sr_packet:
	moveq	#0,d1
	move.b	(a4),d1			; MOV CL,ES:[DI]; MOV BL,CL
	suba.l	a5,a4			; ADD DI,[4978]
	move.w	(sr_colours,pc,d1.w*2),-1(a0) ; SHR BL,1 (x3); AND BL,1Eh; MOV [SI+1],BL; SHR BL,1; MOV [SI],BL
	move.w	(sr_widths,pc,d1.w*2),d1 ; AND CX,0Fh; MOV BP,CX; SHL BP,1 (BP's form)
	add.w	(-$575f,a3,d1.w),d5	; MOV AX,[BP+575E]; ADD [4987],AX
	move.w	(-$585f,a3,d1.w),d6	; ADC DX,[BP+585E]
	addx.w	d6,d2
	move.w	d2,-3(a0)		; MOV [SI+2],DX
	subq.l	#4,a0			; ADD SI,4
	subq.w	#1,d7			; DEC [499A]; JNE
	bne	sr_packet
	move.w	d5,($7ffe-$4987,a3)	; [4987] and [499A] (0) to guest RAM
	clr.w	($7ffe-$499a,a3)
	move.w	d1,d5			; BP: the last packet's
	move.l	a4,d6			; DI past the last packet
	sub.l	a1,d6
	move.w	#$7fff,d7
	sub.w	d6,d7
	movea.w	d7,a5
	move.w	-1(a2,d4.w),d3		; POP BX
	subq.w	#2,d4
	move.w	1(a0),d0		; MOV AX,[SI-2]; MOV [4AE0],AX
	move.w	d0,($7ffe-$4ae0,a3)
	movea.w	#$49da,a4		; MOV SI,49DA; MOV CX,[4998]
	move.w	($7ffe-$4998,a3),d1
	tst.w	d0			; OR AX,AX; JS
	bmi	sr_clipped4
	cmp.w	($7ffe-$4adc,a3),d0	; CMP AX,[4ADC]; JAE
	bcc	sr_clipped4
	move.w	($7ffe-$49da,a3),d0	; MOV AX,[49DA]; OR AX,AX; JS
	bmi	sr_clipped4
	cmp.w	($7ffe-$4ada,a3),d0	; CMP AX,[4ADA]; JAE 23737 (else the clip)
	bcs	sr_clipped4
	movea.w	d0,a5			; MOV DI,[SI]
	move.l	(sp)+,d6		; a0: CS's base (ABI form)
	lsl.l	#4,d6
	lea	-$7fff(a6),a0
	suba.l	d6,a0
	tst.w	($7ffe-$5712,a3)	; TEST [5712],FFFF; JNE
	bne	.near
	cmp.w	($7ffe-$570a,a3),d0	; CMP DI,[570A]; JB
	bcs	.near
	addq.w	#2,d4			; PUSH CS:[B036]; MOV BX,CS:[B038]
	move.w	($7ffe-$b036,a0),-1(a2,d4.w)
	move.w	($7ffe-$b038,a0),d3
	bra	.walk
.near:	addq.w	#2,d4			; PUSH CS:[B032]; MOV BX,CS:[B034]
	move.w	($7ffe-$b032,a0),-1(a2,d4.w)
	move.w	($7ffe-$b034,a0),d3
.walk:	addq.w	#2,a4			; ADD SI,2
	move.w	a5,d6			; SHL DI,1; ADD DI,[4AF8]; MOV DI,[DI]
	add.w	d6,d6
	add.w	($7ffe-$4af8,a3),d6
	move.w	#$7fff,d7
	sub.w	d6,d7
	movea.w	-1(a3,d7.w),a5
	adda.w	($7ffe-$49ba,a3),a5	; ADD DI,[49BA]
	tst.b	G_DF(a6)
	bne	sr_resume
; +2376C..+23798. Its form is its callee's contract, not a transcription: the
; generated cell walk decodes cells only up to the RET planted here, returns through
; the guest stack's word and stores through DS as lower.putseg loads it, and at the
; call every register but d6, d7 and a0 holds guest state, so the bases stay in the
; frame (docs/open-work.md, step 13: the loop's and the walk's measured shares).
; Frame: 0(sp) BP's form of DS (MOV BP,DS), 2(sp) DS, 4(sp) its base, 8(sp) CS's base,
; 12(sp) the cell call's return word, 15(sp) 0 here, 1 in the clipped loop; the clipped
; loop's: 16(sp) the SI pointer after its last drawn span, 20(sp) DI at its end, 22(sp)
; DI after its last drawn span (at first DI at its entry); 24(sp) the last row segment
; sr_segment found in the direct path's window (0: none yet). SI runs as a pointer: a4 = DS base + 8000h - SI (CX <=
; 2D89h: SI never wraps), so -(a4) reads DS:SI and steps SI by 2; SI is set back
; on leaving.
	clr.l	-(sp)			; 24(sp): sr_segment's (none yet)
	clr.l	-(sp)
	clr.l	-(sp)
	move.l	#RET_IP<<16,-(sp)
	move.l	a0,-(sp)
	move.l	a3,-(sp)
	move.w	G_DS(a6),d7
	move.w	d7,-(sp)
	eori.w	#$7fff,d7
	move.w	d7,-(sp)
	moveq	#0,d7
	move.w	a4,d7
	lea	(a3),a4
	adda.l	#$8000,a4
	suba.l	d7,a4
sr_head:
	move.w	a5,d7			; DX in the cells, else the generated dispatch
	sub.w	#$921f,d7
	cmp.w	#$180c,d7
	bcc	sr_leave
	move.w	a5,d2			; MOV DX,DI
	move.w	-(a4),d0		; LODSW
	move.w	d0,d6			; CMP AH,[497C]; JE
	lsr.w	#8,d6
	cmp.b	($7fff-$497c,a3),d6
	beq	sr_skip
	move.w	-(a4),d6		; MOV DI,[SI]; ADD SI,2
	add.w	d6,d6			; SHL DI,1; ADD DI,[4AF8]
	add.w	($7ffe-$4af8,a3),d6
	move.w	#$7fff,d7		; MOV DI,[DI]; ADD DI,[49BA]
	sub.w	d6,d7
	move.w	-1(a3,d7.w),d6
	add.w	($7ffe-$49ba,a3),d6
	movea.w	d6,a5
; A span over MOV cells only in a plain window: their stores from the cells' guest
; bytes, without the plant, the call or the cache (sr_cells; the clipped loop's
; cl_cells): d6 = a5 the RET's cell, d2 DX. The window (the row's segment POP DS takes
; in 32D4h..9000h) is checked by sr_segment when the segment differs from the last one
; found in it (24(sp)); the walk loop's span comes here, the clipped loop's to sr_direct.
	moveq	#0,d7			; the row's segment
	move.w	-1(a2,d4.w),d7
	cmp.w	24(sp),d7		; the walk loop's: the last found in the window
	bne	sr_segment
sr_whole:
	cmp.w	#CP_END+1,d6		; DX to the RET's cell: whole cells inside the run
	bcc	sr_plant
	sub.w	d2,d6
	bcs	sr_plant
	moveq	#3,d5
	and.w	d6,d5
	beq	sr_cells
	bra	sr_plant
; The walk loop's span path from sr_head to here, the cells' run and the loop's end lie
; together: under the 68030's 256-byte instruction cache they evict each other otherwise
; (MEASURED, step 33: sr_head's start and sr_cells' loop on the same lines).
; sr_cells: the span's cells, d6 bytes from DX to the RET's cell DI, run as the call
; would: CALL DX's return word in the stack's slot, per cell its bytes matched as
; MOV [BX+w],AL (88h 87h w) and AL stored at DS:(BX + w) of the row's segment d7,
; then the RET (the slot still the return word) and PUSH DS. AH is CS:[DI] as the
; plant reads it; no CS store is made, so the cell cache is left as it is. Any
; other cell, or a store that reached the slot, writes the segment back and runs
; the span by the plant and the walk (sr_plant): its stores are the same again
; (the row's window does not reach the cells: the bytes stay).
; sr_segment: a segment other than the last found in the window, d7: in 32D4h..9000h it
; is kept and the span goes on to its loop's whole-cells check, else to the plant.
sr_segment:
	cmp.w	#$32d4,d7
	bcs	sr_plant
	cmp.w	#$9001,d7
	bcc	sr_plant
	move.w	d7,24(sp)
	tst.b	15(sp)			; the clipped loop's (its return, no PUSH DS)
	bne	cl_whole
	bra	sr_whole
sr_cells:
	CELLRUN	RET_IP,1,sr_restored
sr_restored:
	subq.w	#1,d1			; LOOP
	bne	sr_head
sr_done:
	move.w	-1(a2,d4.w),d0		; POP AX; JMP 803D
	subq.w	#2,d4
	bsr	sr_si
	moveq	#SR_TAIL,d7
	rts
sr_back:
	swap	d7
	move.w	d7,-1(a2,d4.w)
	movea.l	(4,sp),a3
	bra	sr_plant
sr_plant:
	move.w	a5,d6
	move.w	#$7fff,d7		; MOV AH,CS:[DI]; MOV BYTE CS:[DI],C3
	sub.w	d6,d7
	movea.l	8(sp),a0
	lea	(a0,d7.w),a0
	rol.w	#8,d0
	move.b	(a0),d0
	rol.w	#8,d0
	move.b	#$c3,(a0)
	sub.w	#$921e,d6		; the plant (lower.code_store)
	cmp.w	#$1816,d6
	bcc	sr_planted
	lea	smc_walk_cov-1,a0
	move.b	(a0,d6.w),d7
	beq	sr_planted		; not cached
	cmp.w	#-1,smc_walk_plant
	bne	sr_planthook		; dropped, or one is planted
	subq.b	#1,d7
	beq	sr_planthook		; inside a cell
	move.w	d6,smc_walk_plant
sr_planted:
	move.w	(sp),d5			; MOV BP,DS
	moveq	#0,d6			; POP DS; CALL DX (the same stack word)
	move.w	-1(a2,d4.w),d6
	move.w	12(sp),-1(a2,d4.w)
	move.w	d6,G_DS(a6)		; the segment as lower.putseg loads it
	cmp.w	#$32d4,d6
	bcs	sr_low
	cmp.w	#$9001,d6
	bcc	sr_high
sr_ds:	lsl.l	#4,d6
	lea	-$7fff(a6),a3
	suba.l	d6,a3
	moveq	#0,d7
	move.w	d2,d7
	jsr	smc_walk
	cmp.w	12(sp),d7
	bne	sr_mismatch
	tst.b	15(sp)			; the clipped loop: no PUSH DS
	bne.s	.nopush
	addq.w	#2,d4			; PUSH DS
	move.w	G_DS(a6),-1(a2,d4.w)
.nopush:
	move.w	2(sp),G_DS(a6)		; MOV DS,BP (32D4h..9000h: a plain load)
	movea.l	4(sp),a3
	move.w	#$7fff,d7		; MOV CS:[DI],AH
	sub.w	a5,d7
	movea.l	8(sp),a0
	rol.w	#8,d0
	move.b	d0,(a0,d7.w)
	rol.w	#8,d0
	move.w	a5,d6			; the restore (lower.code_store)
	sub.w	#$921e,d6
	cmp.w	#$1816,d6
	bcc	sr_prest
	cmp.w	smc_walk_plant,d6
	bne	sr_restorehook
	tst.w	d6
	beq	sr_prest
	move.w	d0,d7
	lsr.w	#8,d7
	lea	smc_walk_cov-1,a0
	cmp.b	(a0,d6.w),d7
	bne	sr_restorehook
	move.w	#-1,smc_walk_plant
sr_prest:
	tst.b	15(sp)
	bne	cl_drawn
	bra	sr_restored
sr_planthook:
	jsr	smc_walk_wb
	bra	sr_planted
sr_restorehook:
	jsr	smc_walk_wb
	bra	sr_prest
sr_low:	cmp.w	#$2152,d6		; a window reaching the cells
	bcs	sr_ds
	jsr	smc_expose
	bra	sr_ds
sr_high:
	cmp.w	#$d001,d6
	bcc	.ems
	cmp.w	#$afa0,d6
	bcc	sr_ds
	jsr	rt_vram_ds		; a window meeting the screen
	bra	sr_ds
.ems:	jsr	rt_ems_seg
	bra	sr_ds
sr_skip:				; +2379E
	move.w	-(a4),d6		; MOV DI,[SI]; ADD SI,2
	movea.w	d6,a5
	tst.w	($7ffe-$5712,a3)	; TEST [5712],FFFF; JNE
	bne	.index
	cmp.w	($7ffe-$570a,a3),d6	; CMP DI,[570A]; JB
	bcs	.index
	move.w	-1(a2,d4.w),d0		; POP AX; PUSH CS:[B036]; MOV BX,CS:[B038]
	movea.l	8(sp),a0
	move.w	($7ffe-$b036,a0),-1(a2,d4.w)
	move.w	($7ffe-$b038,a0),d3
.index:	add.w	d6,d6			; +237BC
	add.w	($7ffe-$4af8,a3),d6
	move.w	#$7fff,d7
	sub.w	d6,d7
	movea.w	-1(a3,d7.w),a5
	adda.w	($7ffe-$49ba,a3),a5
	subq.w	#1,d1			; LOOP; POP AX; JMP 803D
	bne	sr_head
	bra	sr_done
sr_si:					; SI back from the pointer; drops the frame
	move.l	4+4(sp),d6
	add.l	#$8000,d6
	sub.l	a4,d6
	movea.w	d6,a4
	move.l	(sp)+,a0
	lea	28(sp),sp
	jmp	(a0)
sr_leave:
	bsr	sr_si
sr_resume:
	moveq	#SR_WALK,d7
	rts
sr_mismatch:				; the generated call's return check
	bsr	sr_si
	addq.l	#4,sp
	move.l	#CSW,d6
	jmp	rt_ret_mismatch
; +237CF..+2386A, the clipped row: per span (SI at its start, its colour word at
; SI + 2, its end at SI + 4) AX = [SI+2]; a span of colour [497Ch] is skipped; its
; start clamped to [4ADAh] (below 0 or below it), past [4ADCh] skipped; else the row's
; segment pushed and BX loaded as the walk setup does (by the clamped start), DX its
; start's cell; an end below 0 or below [4ADAh] pops the segment into AX and skips;
; else the end clamped to [4ADCh] + 1, a RET planted at its cell, the segment popped
; into DS, DX called (the return +23855, no PUSH DS after) and the RET restored.
;
; Here the skips leave no state behind as they go: AX, BX, DX and the stack word are
; set again at the end from the last spans that set them (the last span's [SI+2],
; or the segment where it popped it; BX, DX and the word from the last span past
; the start bounds since the last drawn span, a5 the pointer to it). A drawn span
; is made as the walk loop makes one (CELLRUN, else sr_plant), with the return +23855
; and no PUSH DS. DF set or more than 63 spans (the span list, 4 bytes a span from
; 49DAh, then reaches the bounds at 4ADAh) leave at +237CF (the generated loop) at
; once, a drawn span's start or end cell outside the cells with the state at its head.
sr_clipped4:
	move.l	(sp)+,d6		; CS
	tst.b	G_DF(a6)
	bne	sr_clipped
	cmp.w	#63,d1			; the span list past 4AD9h: over the bounds it reads
	bhi	sr_clipped
	lsl.l	#4,d6			; a0: CS's base (ABI form)
	lea	-$7fff(a6),a0
	suba.l	d6,a0
	moveq	#0,d7			; a4: DS:SI as a pointer, -(a4) reads it
	move.w	a4,d7
	lea	(a3),a4
	adda.l	#$8000,a4
	suba.l	d7,a4
	clr.l	-(sp)			; the frame (sr_head's)
	move.w	a5,-(sp)
	move.w	a5,-(sp)
	move.l	a4,-(sp)
	move.l	#RET_IPC<<16|1,-(sp)
	move.l	a0,-(sp)
	move.l	a3,-(sp)
	move.w	G_DS(a6),d7
	move.w	d7,-(sp)
	eori.w	#$7fff,d7
	move.w	d7,-(sp)
	suba.l	a5,a5			; no span past the start bounds yet
; d6.b the skipped colour [497C], a0.w [4ADA] (the loop and cl_draw's tests store
; nothing: both read again at cl_reload after a drawn span's stores). A start below 0
; or below [4ADA] clamps to [4ADA]; for the test against [4ADC] (not below 0 here)
; below [4ADA] alone gives the same.
; The span path, cl_reload through the drawn span's cells to cl_drawn, is one block, the
; settle and the leave after it: between the loop and cl_draw the settle put cold code
; inside the 68030's 256-byte instruction cache's working set (step 33's finding for
; the walk loop).
cl_reload:
	move.b	($7fff-$497c,a3),d6
	movea.w	($7ffe-$4ada,a3),a0
cl_loop:
	cmp.b	-4(a4),d6		; MOV AX,[SI+2]; CMP AH,[497C]; JE
	beq.s	cl_next
	move.w	-2(a4),d7		; MOV DI,[SI]: clamped; CMP DI,[4ADC]; JG
	cmp.w	a0,d7
	bge.s	.in
	move.w	a0,d7
.in:	cmp.w	($7ffe-$4adc,a3),d7
	bgt.s	cl_next
	move.w	-6(a4),d7		; MOV DI,[SI+4]; OR DI,DI; JS; CMP DI,[4ADA]; JL
	bmi.s	cl_eskip
	cmp.w	a0,d7
	bge	cl_draw
cl_eskip:
	movea.l	a4,a5			; the segment pushed and popped, BX and DX set
cl_next:
	subq.l	#4,a4			; ADD SI,4; DEC CX; JE
	subq.w	#1,d1
	bne.s	cl_loop
	bra	cl_settle
; cl_draw: d7 the span's end (not below 0 or [4ADA]). Its end's cell (the RET's) and
; its start's cell first: either outside the cells, it leaves (the generated code
; makes the call and its code writes) before any state is set.
cl_draw:
	cmp.w	($7ffe-$4adc,a3),d7	; CMP DI,[4ADC]; JLE; MOV DI,[4ADC]; INC DI
	ble.s	.end
	move.w	($7ffe-$4adc,a3),d7
	addq.w	#1,d7
.end:	add.w	d7,d7			; SHL DI,1; ADD DI,[4AF8]; MOV DI,[DI]; ADD DI,[49BA]
	add.w	($7ffe-$4af8,a3),d7
	neg.w	d7
	add.w	#$7fff,d7
	move.w	-1(a3,d7.w),d7
	add.w	($7ffe-$49ba,a3),d7
	cmp.w	#$921f,d7		; the RET in the cells (CS:921F..AA33)
	bcs	cl_settle
	cmp.w	#CP_END,d7
	bcc	cl_settle
	swap	d7			; DI high
	move.w	-2(a4),d6		; MOV DI,[SI]: clamped
	bmi.s	.left
	cmp.w	a0,d6
	bge.s	.in
.left:	move.w	a0,d6
.in:	move.w	d6,d7			; the clamped start low
	add.w	d6,d6			; SHL DI,1; ADD DI,[4AF8]; MOV DX,[DI]; ADD DX,[49BA]
	add.w	($7ffe-$4af8,a3),d6
	neg.w	d6
	add.w	#$7fff,d6
	move.w	-1(a3,d6.w),d6
	add.w	($7ffe-$49ba,a3),d6
	cmp.w	#$921f,d6		; DX in the cells, else the generated dispatch
	bcs	cl_settle
	cmp.w	#$aa2b,d6
	bcc	cl_settle
	move.w	d6,d2			; DX
	move.w	-4(a4),d0		; AX: [SI+2]
	movea.l	8(sp),a0
	tst.w	($7ffe-$5712,a3)	; TEST [5712],FFFF; JNE
	bne.s	.near
	cmp.w	($7ffe-$570a,a3),d7	; CMP DI,[570A]; JAE
	bcs.s	.near
	addq.w	#2,d4			; PUSH CS:[B036]; MOV BX,CS:[B038]
	move.w	($7ffe-$b036,a0),-1(a2,d4.w)
	move.w	($7ffe-$b038,a0),d3
	bra.s	.di
.near:	addq.w	#2,d4			; PUSH CS:[B032]; MOV BX,CS:[B034]
	move.w	($7ffe-$b032,a0),-1(a2,d4.w)
	move.w	($7ffe-$b034,a0),d3
.di:	swap	d7			; DI
	movea.w	d7,a5
	move.w	a5,d6			; over MOV cells only in a plain window
sr_direct:
	moveq	#0,d7			; the row's segment
	move.w	-1(a2,d4.w),d7
	cmp.w	24(sp),d7		; the clipped loop's: the last found in the window
	bne	sr_segment
cl_whole:
	cmp.w	#CP_END+1,d6		; DX to the RET's cell: whole cells inside the run
	bcc	sr_plant
	sub.w	d2,d6
	bcs	sr_plant
	moveq	#3,d5
	and.w	d6,d5
	bne	sr_plant
cl_cells:
	CELLRUN	RET_IPC,0,cl_drawn
cl_drawn:
	subq.l	#4,a4			; ADD SI,4; DEC CX; JE
	move.l	a4,16(sp)
	move.w	a5,22(sp)		; DI: the RET's cell
	suba.l	a5,a5
	subq.w	#1,d1
	bne	cl_reload
; cl_settle: a4 at the span after the last one run. AX the last span's [SI+2] unless
; it was drawn (or none ran: AX as it is); then a5's span's segment push (into AX
; where it is the last), BX and DX. d1: 0 at the row's end, else the span at a4
; leaves at +237CF.
cl_settle:
	movea.l	a4,a0			; DI: the last span past the colour test since the
	move.b	($7fff-$497c,a3),d6	; last drawn one (else that one's, or the entry's)
.scan:	cmpa.l	16(sp),a0
	beq.s	.drawn
	cmp.b	(a0),d6
	bne.s	.span
	addq.l	#4,a0
	bra.s	.scan
.drawn:	move.w	22(sp),d7
	bra.s	.di
.span:	move.w	2(a0),d7		; its start, clamped: past [4ADC] DI is that
	bmi.s	.dl
	cmp.w	($7ffe-$4ada,a3),d7
	bge.s	.ds
.dl:	move.w	($7ffe-$4ada,a3),d7
.ds:	cmp.w	($7ffe-$4adc,a3),d7
	bgt.s	.di
	move.w	-2(a0),d7		; else its end (the span popped its segment)
.di:	move.w	d7,20(sp)
	cmpa.l	16(sp),a4
	beq.s	.ax
	move.w	(a4),d0			; AX: the last span's [SI+2]
.ax:	move.l	a5,d7
	beq.s	.out
	move.w	-2(a5),d7		; its start, clamped
	bmi.s	.left
	cmp.w	($7ffe-$4ada,a3),d7
	bge.s	.start
.left:	move.w	($7ffe-$4ada,a3),d7
.start:	movea.l	8(sp),a0
	tst.w	($7ffe-$5712,a3)	; TEST [5712],FFFF; JNE
	bne.s	.near
	cmp.w	($7ffe-$570a,a3),d7	; CMP DI,[570A]; JAE
	bcs.s	.near
	move.w	($7ffe-$b036,a0),d6	; PUSH CS:[B036]; MOV BX,CS:[B038]
	move.w	($7ffe-$b038,a0),d3
	bra.s	.push
.near:	move.w	($7ffe-$b032,a0),d6	; PUSH CS:[B032]; MOV BX,CS:[B034]
	move.w	($7ffe-$b034,a0),d3
.push:	addq.w	#2,d4			; the stack word (popped again)
	move.w	d6,-1(a2,d4.w)
	subq.w	#2,d4
	lea	4(a4),a0		; the last span: POP AX
	cmpa.l	a0,a5
	bne.s	.dx
	move.w	d6,d0
.dx:	add.w	d7,d7			; SHL DI,1; ADD DI,[4AF8]; MOV DX,[DI]; ADD DX,[49BA]
	add.w	($7ffe-$4af8,a3),d7
	move.w	#$7fff,d6
	sub.w	d7,d6
	move.w	-1(a3,d6.w),d2
	add.w	($7ffe-$49ba,a3),d2
.out:	movea.w	20(sp),a5		; DI
	tst.w	d1
	bne.s	cl_leave
	bsr	sr_si
	moveq	#SR_TAIL,d7
	rts
cl_leave:
	bsr	sr_si
sr_clipped:
	moveq	#SR_CLIPPED,d7
	rts
sr_tail4:
	addq.l	#4,sp
sr_tail:
	moveq	#SR_TAIL,d7
	rts
sr_decline4:
	addq.l	#4,sp
sr_decline:
	moveq	#0,d7
	rts

; rt_hle_cell_patch: FLIGHT.OVL+24927 to its RETs at +249F0 (resume 1) and +24A4E
; (resume 2), the cell operand patcher: the destination word of each MOV cell of the
; scaled sprite's run (+24A4F.., D16) for the current orientation. Per cell from the
; point list at DS:[5704h] + 1Eh (x, y words; BX steps by 4): AX = x - x0, DI = y - y0;
; DX the word CS:[AA40h + 2|DI|] (the screen rows' offsets), negated when DI is negative
; with [570Eh] 0 or not negative with [570Eh] set; then DX - AX with [570Ch] set, else
; DX + AX, stored at CS:[SI] (SI to the next cell by 4). [5712h] 0: [5708h] / 2 cells
; from [49BCh] + 2 with x0, y0 at [5736h], [5738h], then 10 bytes on (the reload cell)
; as many with [573Eh], [5740h] (RET +249F0); else [5708h] cells from [49BEh] + 2 with
; [573Ah], [573Ch] (RET +24A4E).
;
; Here: the same stores in the original's order, each followed by the cell cache's
; store hook (lower.code_store: smc_walk_wb on the word's two bytes, the second first,
; as smc.py's _ww) while the cache is not dropped. The registers and flags as the
; original leaves them: CX 0, BX past the last point, SI past the last cell, AX, DX
; and DI the last cell's; ADD SI,4's flags.
;
; Declined (d7 = 0) before any write: TF set; DS above 9000h or below CS + 1000h (the
; point list's window meets neither the cells nor the code); a cell count of 0 (LOOP
; would run 65536 times); a cell's word outside the cells (CS:921Fh..AA33h); the point
; list's words past FFFFh.

CP_FIRST	equ	$921f		; the cells' first byte in CS (+24A4F)
CP_END		equ	$aa34		; past the cells' last byte (smc.py span)
CP_ROWS		equ	$aa40		; CS: the screen rows' offsets

	xdef	rt_hle_cell_patch
rt_hle_cell_patch:
	tst.b	G_TF(a6)
	bne	cp_no
	moveq	#0,d7
	move.w	G_DS(a6),d7
	cmp.w	#$9000,d7
	bhi	cp_no
	sub.l	d6,d7
	cmp.l	#$1000,d7
	blt	cp_no
	movea.l	d6,a0			; CS
	moveq	#0,d6			; the cells a loop: [5708], or half of it twice
	move.w	($7ffe-$5708,a3),d6
	moveq	#0,d7
	tst.w	($7ffe-$5712,a3)
	bne.s	.one
	lsr.w	#1,d6
	beq	cp_no
	move.w	($7ffe-$49bc,a3),d7
	addq.l	#2,d7			; SI: the first cell's word
	cmp.l	#CP_FIRST,d7
	bcs	cp_no
	lsl.l	#3,d6			; past the last word: SI + 8 * count + 8
	add.l	d6,d7
	addq.l	#8,d7
	bra.s	.end
.one:	tst.w	d6
	beq	cp_no
	move.w	($7ffe-$49be,a3),d7
	addq.l	#2,d7
	cmp.l	#CP_FIRST,d7
	bcs	cp_no
	lsl.l	#2,d6			; SI + 4 * count - 2
	add.l	d6,d7
	subq.l	#2,d7
.end:	cmp.l	#CP_END,d7
	bhi	cp_no
	moveq	#0,d7			; the points: 4 bytes a cell from BX + 1Eh
	move.w	($7ffe-$5704,a3),d7
	add.l	#$1e,d7
	add.l	d6,d7
	cmp.l	#$10000,d7
	bhi	cp_no
	movem.l	d4-d5/a1-a2,-(sp)
	move.l	a0,d6			; a0: CS's base (ABI form)
	lsl.l	#4,d6
	lea	-$7fff(a6),a0
	suba.l	d6,a0
	move.w	($7ffe-$5704,a3),d3	; MOV BX,[5704]
	tst.w	($7ffe-$5712,a3)	; TEST [5712],FFFF; JE
	bne	cp_one
	move.w	($7ffe-$49bc,a3),d6	; MOV SI,[49BC]; ADD SI,2
	addq.w	#2,d6
	movea.w	d6,a4
	move.w	($7ffe-$5708,a3),d1	; MOV CX,[5708]; SHR CX,1
	lsr.w	#1,d1
	move.w	($7ffe-$5736,a3),d4
	move.w	($7ffe-$5738,a3),d5
	bsr	cp_loop
	adda.w	#$a,a4			; ADD SI,0Ah
	move.w	($7ffe-$5708,a3),d1	; MOV CX,[5708]; SHR CX,1
	lsr.w	#1,d1
	move.w	($7ffe-$573e,a3),d4
	move.w	($7ffe-$5740,a3),d5
	bsr	cp_loop
	moveq	#1,d1			; RET +249F0
	bra.s	cp_done
cp_one:	move.w	($7ffe-$49be,a3),d6	; +249F1: MOV SI,[49BE]; ADD SI,2
	addq.w	#2,d6
	movea.w	d6,a4
	move.w	($7ffe-$5708,a3),d1	; MOV CX,[5708]
	move.w	($7ffe-$573a,a3),d4
	move.w	($7ffe-$573c,a3),d5
	bsr	cp_loop
	moveq	#2,d1			; RET +24A4E
cp_done:
	movea.w	d7,a5			; DI
	move.w	a4,d7			; ADD SI,4's flags
	subq.w	#4,d7
	move.b	d7,G_AF(a6)
	eori.b	#4,G_AF(a6)
	addq.w	#4,d7
	move.w	ccr,G_FL(a6)
	move.b	d7,G_PF(a6)
	eor.b	d7,G_AF(a6)
	movea.w	d7,a4			; SI
	movem.l	(sp)+,d4-d5/a1-a2
	and.l	#$ffff,d0
	and.l	#$ffff,d2
	and.l	#$ffff,d3
	move.l	d1,d7
	moveq	#0,d1			; CX
	rts
cp_no:	moveq	#0,d7
	rts

; cp_loop: one patch loop, d1 (not 0) cells from SI (a4) and the points from BX (d3),
; x0 d4, y0 d5; a0 CS's base. a1 runs over the points (DS:BX + 1Eh), a2 over the
; cells' words (CS:SI). Leaves AX d0, DX d2, DI d7, BX d3 and SI a4 past the last.
cp_loop:
	moveq	#0,d6
	move.w	d3,d6
	add.l	#$1e,d6
	lea	($7ffe,a3),a1
	suba.l	d6,a1
	moveq	#0,d6
	move.w	a4,d6
	lea	($7ffe,a0),a2
	suba.l	d6,a2
	move.w	d1,d6			; BX: 4 bytes a cell
	lsl.w	#2,d6
	add.w	d6,d3
.cell:	move.w	(a1),d0			; MOV AX,[BX+1E]; ADD BX,2; SUB AX,x0
	sub.w	d4,d0
	move.w	-2(a1),d7		; MOV DI,[BX+1E]; ADD BX,2; SUB DI,y0; JNS
	subq.l	#4,a1
	sub.w	d5,d7
	bpl.s	.pos
	neg.w	d7			; NEG DI; SHL DI,1; MOV DX,CS:[DI+AA40]
	add.w	d7,d7
	move.w	#($7ffe-CP_ROWS)&$ffff,d6
	sub.w	d7,d6
	move.w	(a0,d6.w),d2
	tst.w	($7ffe-$570e,a3)	; TEST [570E],FFFF; JE; NEG DX
	beq.s	.sum
	neg.w	d2
	bra.s	.sum
.pos:	add.w	d7,d7			; SHL DI,1; MOV DX,CS:[DI+AA40]
	move.w	#($7ffe-CP_ROWS)&$ffff,d6
	sub.w	d7,d6
	move.w	(a0,d6.w),d2
	tst.w	($7ffe-$570e,a3)	; TEST [570E],FFFF; JNE; NEG DX
	bne.s	.sum
	neg.w	d2
.sum:	tst.w	($7ffe-$570c,a3)	; TEST [570C],FFFF; JE
	beq.s	.add
	sub.w	d0,d2			; SUB DX,AX
	bra.s	.st
.add:	add.w	d0,d2			; ADD DX,AX
.st:	move.w	d2,(a2)			; MOV CS:[SI],DX
	subq.l	#4,a2
	tst.w	smc_walk_plant		; the store hook (lower.code_store)
	bne.s	.hook
.next:	addq.w	#4,a4			; ADD SI,4; LOOP
	subq.w	#1,d1
	bne.s	.cell
	rts
.hook:	movem.l	d7/a0,-(sp)
	move.w	a4,d6			; 1 + the second byte's offset in the cells
	sub.w	#CP_FIRST-2,d6
	jsr	smc_walk_wb
	subq.w	#1,d6			; the first byte
	jsr	smc_walk_wb
	movem.l	(sp)+,d7/a0
	bra.s	.next

; sr_packet's tables, by the packet byte.
sr_colours:
SR_B	set	0
	rept	256
	dc.w	((((SR_B>>3)&$1e)<<8)|((SR_B>>4)&$f))
SR_B	set	SR_B+1
	endr
sr_widths:
SR_B	set	0
	rept	256
	dc.w	(((SR_B&$f)*2)^$7fff)
SR_B	set	SR_B+1
	endr
