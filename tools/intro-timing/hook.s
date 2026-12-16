; translator/emit.py's diagnostic hook ABI, without the replay's IRQ dispatch.
	section .text,code
	xdef rt_replay_point
	xref intro_copy_point

rt_replay_point:
	move.w ccr,-(sp)
	movem.l d0-d7/a0-a6,-(sp)
	move.l 66(sp),-(sp)
	jsr intro_copy_point
	addq.l #4,sp
	movem.l (sp)+,d0-d7/a0-a6
	move.w (sp)+,ccr
	rts
