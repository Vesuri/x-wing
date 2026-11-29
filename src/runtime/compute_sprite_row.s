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
; row. A span of colour [497Ch] is skipped. The clipped row (+237CF) stays
; generated: the exit (d7 = 1).
;
; Here: the same instructions in the original's order. The packet bytes are read
; through the EMS guard (rt_ems_es) once for the row's CX bytes. The walk loop:
; per span the RET plant and restore through the cell cache's store bookkeeping
; (lower.code_store, inline; smc_walk_wb otherwise), the row's segment popped as
; lower.putseg loads it (smc_expose for a window reaching the cells, rt_vram_ds
; for one meeting the screen, rt_ems_seg in the EMS frame) and DS restored, and
; the generated cell walk called with the guest return 7F62h pushed; a return
; elsewhere goes to rt_ret_mismatch as the generated return check does. A span
; start outside the cells or DF set resumes at the loop head +2376C (the
; generated call dispatches).
;
; Declined (d7 = 0) before any guard call or write: DS above 9000h or below
; CS + 1000h (its window reaches no code: no store meets the cells or the RET
; the walk executes), CX above 2D89h (the span list ends below 10000h), and, for
; a row the packet loop reads (CX not 0), DI stepping other than by 1 or -1, or
; the packet bytes wrapping at FFFFh. A decline after the guard call changes no
; guest state (the guard only brings frame pages up to date): none follows it.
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
CSW		equ	LOADSEG+$200e	; FLIGHT.OVL's code segment here
RET_IP		equ	$7f62		; +23792: the cell call's return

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
.plain:	moveq	#0,d7
	move.w	G_ES(a6),d7
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1
.read:	move.w	d1,($7ffe-$4998,a3)	; MOV [4998],CX
	tst.w	($7ffe-$4adc,a3)	; TEST [4ADC],FFFF; JNS
	bmi	sr_tail4
	move.w	($7ffe-$4985,a3),d2	; MOV DX,[4985]
	clr.w	($7ffe-$4987,a3)	; MOV [4987],0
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
	add.w	d0,($7ffe-$4987,a3)	; ADD [4987],AX
	move.w	-1(a3,d7.w),d6		; ADC DX,[SI+585E]
	addx.w	d6,d2
sr_spans:
	move.w	d2,($7ffe-$49da,a3)	; MOV SI,49DA; MOV [SI],DX; ADD SI,2
	movea.w	#$49dc,a4
	move.w	($7ffe-$4998,a3),d0	; MOV AX,[4998]; MOV [499A],AX
	move.w	d0,($7ffe-$499a,a3)
	addq.w	#2,d4			; PUSH BX
	move.w	d3,-1(a2,d4.w)
	lea	($7fff-$49dc,a3),a0	; DS:SI
sr_packet:
	move.w	#$7fff,d7		; MOV CL,ES:[DI]; MOV BL,CL
	sub.w	a5,d7
	move.b	(0,a1,d7.w),d1
	move.b	d1,d3
	and.w	#$f,d1			; AND CX,0Fh
	move.w	d1,d5			; MOV BP,CX; SHL BP,1
	add.w	d5,d5
	eori.w	#$7fff,d5
	lsr.b	#3,d3			; SHR BL,1 (x3); AND BL,1Eh
	and.b	#$1e,d3
	move.b	d3,-1(a0)		; MOV [SI+1],BL
	lsr.b	#1,d3			; SHR BL,1; MOV [SI],BL
	move.b	d3,(a0)
	move.w	(-$575f,a3,d5.w),d0	; MOV AX,[BP+575E]
	add.w	d0,($7ffe-$4987,a3)	; ADD [4987],AX
	move.w	(-$585f,a3,d5.w),d6	; ADC DX,[BP+585E]
	addx.w	d6,d2
	move.w	d2,-3(a0)		; MOV [SI+2],DX
	addq.w	#4,a4			; ADD SI,4
	subq.l	#4,a0
	adda.w	($7ffe-$4978,a3),a5	; ADD DI,[4978]
	subq.w	#1,($7ffe-$499a,a3)	; DEC [499A]; JNE
	bne	sr_packet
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
; +2376C..+23798. Frame: 0(sp) BP's form of DS (MOV BP,DS), 2(sp) DS, 4(sp) its
; base, 8(sp) CS's base. SI runs as a pointer: a4 = DS base + 8000h - SI (CX <=
; 2D89h: SI never wraps), so -(a4) reads DS:SI and steps SI by 2; SI is set back
; on leaving.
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
	move.w	#RET_IP,-1(a2,d4.w)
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
	cmp.w	#RET_IP,d7
	bne	sr_mismatch
	addq.w	#2,d4			; PUSH DS
	move.w	G_DS(a6),-1(a2,d4.w)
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
	bcc	sr_restored
	cmp.w	smc_walk_plant,d6
	bne	sr_restorehook
	tst.w	d6
	beq	sr_restored
	move.w	d0,d7
	lsr.w	#8,d7
	lea	smc_walk_cov-1,a0
	cmp.b	(a0,d6.w),d7
	bne	sr_restorehook
	move.w	#-1,smc_walk_plant
sr_restored:
	subq.w	#1,d1			; LOOP
	bne	sr_head
sr_done:
	move.w	-1(a2,d4.w),d0		; POP AX; JMP 803D
	subq.w	#2,d4
	bsr	sr_si
	moveq	#SR_TAIL,d7
	rts
sr_planthook:
	jsr	smc_walk_wb
	bra	sr_planted
sr_restorehook:
	jsr	smc_walk_wb
	bra	sr_restored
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
	lea	12(sp),sp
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
sr_clipped4:
	addq.l	#4,sp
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
