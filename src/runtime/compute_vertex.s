; Native compute row (annotations/hle.csv kind compute, resume continue; Secret
; Weapons of the Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py),
; on the generated state-block equates. Owner decision 2026-11-25 (docs/design.md,
; "P8 hand natives"): FLIGHT's vertex transform.
;
; rt_hle_vertex_transform: FLIGHT.OVL+20D60..+20EA6 (the routine at +20D5F after its
; PUSH BP), to its continuation at +20EA9 (POP BP). [2AFB] vertices of three words
; at ES:SI to three dwords each at DS:DI. Per vertex, with CX twice the vertices left
; and the slot BP = CX & 1Fh, each word w (component j = 0, 1, 2) either refers to
; an earlier vertex (high byte 7Fh: the three words at slot (w + CL) & 1Fh of the
; component's three caches) or is multiplied by the matrix row [2EF2h + 6j] (the
; high words of three signed products); the three words go to the component's
; caches at slot BP (2DD2h + 60h j + 20h t). The dword t is the sign-extended sum of
; the three components' word t plus the translation dword [2AC6h + 4t]; [2AD9] counts
; the vertices whose third dword is not negative.
;
; Here: the same reads and writes in the original's order (the input words, the
; matrix and the caches read from guest memory when the original reads them), the
; sums in registers. The registers as the original leaves them: AX DX the last
; vertex's third dword, BX its third word (or its last cache word), CX 0, BP 2, SI and
; DI past the vertices; the flags of SUB CX,2 reaching 0 (ZF, PF; CF OF SF AF clear).
;
; Declined (d7 = 0) before any guard call or write: TF set; DS above 9000h or below
; CS + 1000h (no store meets code); no vertices (the original's count wraps); the
; output past FFFFh or meeting DS:2AC6h..2F03h (the translation, the counter, the
; count, the caches and the matrix: the sums are held in registers); the input past
; FFFFh or past 9FFFFh (ES A000h..D000h with it). Input in the EMS frame (ES D001h or above)
; through the EMS guard (rt_ems_es) once for all its bytes.
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_vertex_transform
	xref	rt_ems_es

	section	.text,code

rt_hle_vertex_transform:
	tst.b	G_TF(a6)
	bne	vx_no
	moveq	#0,d7
	move.w	G_DS(a6),d7
	cmp.w	#$9000,d7
	bhi	vx_no
	sub.l	d6,d7
	cmp.l	#$1000,d7
	blt	vx_no
	movem.l	d0/d2-d5/a2/a4/a5,-(sp)
	moveq	#0,d0
	move.w	($7ffe-$2afb,a3),d0	; MOV CX,[2AFB]: the vertices
	beq	vx_decline
	moveq	#0,d2
	move.w	a5,d2			; DI
	move.l	d0,d3
	mulu.w	#12,d3
	add.l	d2,d3			; the output's end
	cmp.l	#$10000,d3
	bhi	vx_decline
	cmp.l	#$2ac6,d3
	bls.s	.out
	cmp.w	#$2f04,d2
	bcs	vx_decline		; it meets 2AC6h..2F03h
.out:	move.w	d3,-(sp)		; DI past the vertices
	moveq	#0,d7
	move.w	a4,d7			; SI
	move.l	d0,d6
	mulu.w	#6,d6			; the input bytes
	move.l	d7,d2
	add.l	d6,d2
	cmp.l	#$10000,d2
	bhi	vx_decline2
	move.w	d2,-(sp)		; SI past the vertices
	move.w	G_ES(a6),d3
	cmp.w	#$d001,d3
	bcc.s	.ems
	moveq	#0,d4
	move.w	d3,d4
	lsl.l	#4,d4
	add.l	d4,d2			; the input's end, linear (ES A000h..D000h included)
	cmp.l	#$a0000,d2
	bhi	vx_decline4
	bra.s	.go
.ems:	jsr	rt_ems_es		; a1: the base for these bytes
.go:	moveq	#0,d7
	move.w	a4,d7
	lea	$7ffe(a1),a4
	suba.l	d7,a4			; a4: the vertex's first word
	movea.l	a3,a5
	adda.l	#$8000,a5
	moveq	#0,d7
	move.w	(4+28+2,sp),d7		; the entry DI: the saved a5's low word
	suba.l	d7,a5			; a5: above the first dword
	clr.b	($7fff-$2ad9,a3)	; MOV BYTE [2AD9],0
	move.w	d0,d1
	add.w	d1,d1			; SHL CX,1

.vertex:
	move.w	d1,d5
	and.w	#$1f,d5			; BP = CX & 1Fh
	movea.l	a3,a0
	suba.w	d5,a0			; a0: the caches at slot BP
	moveq	#0,d0
	moveq	#0,d2
	moveq	#0,d3

	; component 0: the caches 2DD2h 2DF2h 2E12h, the matrix 2EF2h
	move.w	(a4),d4
	cmpi.b	#$7f,(a4)
	beq.s	.r0
	move.w	d4,d6
	muls.w	($7ffe-$2ef2,a3),d6
	swap	d6
	move.w	d6,($7ffe-$2dd2,a0)
	add.w	d6,d0
	move.w	d4,d6
	muls.w	($7ffe-$2ef4,a3),d6
	swap	d6
	move.w	d6,($7ffe-$2df2,a0)
	add.w	d6,d2
	move.w	d4,d6
	muls.w	($7ffe-$2ef6,a3),d6
	swap	d6
	move.w	d6,($7ffe-$2e12,a0)
	add.w	d6,d3
	bra.s	.c1
.r0:	move.w	d4,d7
	add.w	d1,d7
	and.w	#$1f,d7
	movea.l	a3,a2
	suba.w	d7,a2
	move.w	($7ffe-$2dd2,a2),d6
	move.w	d6,($7ffe-$2dd2,a0)
	add.w	d6,d0
	move.w	($7ffe-$2df2,a2),d6
	move.w	d6,($7ffe-$2df2,a0)
	add.w	d6,d2
	move.w	($7ffe-$2e12,a2),d4
	move.w	d4,($7ffe-$2e12,a0)
	add.w	d4,d3

	; component 1: the caches 2E32h 2E52h 2E72h, the matrix 2EF8h
.c1:	move.w	-2(a4),d4
	cmpi.b	#$7f,-2(a4)
	beq.s	.r1
	move.w	d4,d6
	muls.w	($7ffe-$2ef8,a3),d6
	swap	d6
	move.w	d6,($7ffe-$2e32,a0)
	add.w	d6,d0
	move.w	d4,d6
	muls.w	($7ffe-$2efa,a3),d6
	swap	d6
	move.w	d6,($7ffe-$2e52,a0)
	add.w	d6,d2
	move.w	d4,d6
	muls.w	($7ffe-$2efc,a3),d6
	swap	d6
	move.w	d6,($7ffe-$2e72,a0)
	add.w	d6,d3
	bra.s	.c2
.r1:	move.w	d4,d7
	add.w	d1,d7
	and.w	#$1f,d7
	movea.l	a3,a2
	suba.w	d7,a2
	move.w	($7ffe-$2e32,a2),d6
	move.w	d6,($7ffe-$2e32,a0)
	add.w	d6,d0
	move.w	($7ffe-$2e52,a2),d6
	move.w	d6,($7ffe-$2e52,a0)
	add.w	d6,d2
	move.w	($7ffe-$2e72,a2),d4
	move.w	d4,($7ffe-$2e72,a0)
	add.w	d4,d3

	; component 2: the caches 2E92h 2EB2h 2ED2h, the matrix 2EFEh
.c2:	move.w	-4(a4),d4
	cmpi.b	#$7f,-4(a4)
	beq.s	.r2
	move.w	d4,d6
	muls.w	($7ffe-$2efe,a3),d6
	swap	d6
	move.w	d6,($7ffe-$2e92,a0)
	add.w	d6,d0
	move.w	d4,d6
	muls.w	($7ffe-$2f00,a3),d6
	swap	d6
	move.w	d6,($7ffe-$2eb2,a0)
	add.w	d6,d2
	move.w	d4,d6
	muls.w	($7ffe-$2f02,a3),d6
	swap	d6
	move.w	d6,($7ffe-$2ed2,a0)
	add.w	d6,d3
	bra.s	.sum
.r2:	move.w	d4,d7
	add.w	d1,d7
	and.w	#$1f,d7
	movea.l	a3,a2
	suba.w	d7,a2
	move.w	($7ffe-$2e92,a2),d6
	move.w	d6,($7ffe-$2e92,a0)
	add.w	d6,d0
	move.w	($7ffe-$2eb2,a2),d6
	move.w	d6,($7ffe-$2eb2,a0)
	add.w	d6,d2
	move.w	($7ffe-$2ed2,a2),d4	; BX: the last cache word
	move.w	d4,($7ffe-$2ed2,a0)
	add.w	d4,d3

.sum:	ext.l	d0			; CWD; ADD/ADC the translation
	add.l	($7ffc-$2ac6,a3),d0
	move.l	d0,-(a5)
	ext.l	d2
	add.l	($7ffc-$2aca,a3),d2
	move.l	d2,-(a5)
	ext.l	d3
	add.l	($7ffc-$2ace,a3),d3
	bmi.s	.neg
	addq.b	#1,($7fff-$2ad9,a3)	; INC BYTE [2AD9]
.neg:	move.l	d3,-(a5)
	subq.l	#6,a4			; ADD SI,6
	subq.w	#2,d1			; SUB CX,2; JE
	bne	.vertex

	movea.l	d4,a0			; BX
	move.l	d3,d6			; DX:AX
	move.w	(sp)+,d7		; SI
	movea.w	d7,a4
	move.w	(sp)+,d7		; DI
	movem.l	(sp)+,d0/d2-d5/a2
	addq.l	#8,sp			; the entry SI and DI
	movea.w	d7,a5
	move.w	d6,d0			; AX
	swap	d6
	move.w	d6,d2			; DX
	move.w	a0,d3			; BX
	move.w	#2^$7fff,d5		; BP 2
	move.b	#4,G_FL+1(a6)		; SUB CX,2 to 0: ZF; CF OF SF clear
	clr.b	G_PF(a6)		; the result byte 0: PF
	clr.b	G_AF(a6)
	moveq	#1,d7			; the continuation
	rts

vx_decline4:
	addq.l	#2,sp
vx_decline2:
	addq.l	#2,sp
vx_decline:
	movem.l	(sp)+,d0/d2-d5/a2/a4/a5
vx_no:	moveq	#0,d7
	rts
