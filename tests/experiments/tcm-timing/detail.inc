    // Sample setup values BEFORE the positive edge. No writes to the model.
    static unsigned long long t = 0;
    ++t;
    const auto *r=dut.rootp;
#define TOP(x) r->scr1_top_axi__DOT__##x
#define PIPE(x) r->scr1_top_axi__DOT__i_core_top__DOT__i_pipe_top__DOT__##x
#define HDU(x) r->scr1_top_axi__DOT__i_core_top__DOT__i_pipe_top__DOT__i_pipe_hdu__DOT__##x
#define TCM(x) r->scr1_top_axi__DOT__i_tcm__DOT__##x
    auto st=HDU(dbg_state);
    auto ss=(HDU(hart_runctrl)>>1)&1;
    auto pb=(HDU(hart_runctrl)>>4)&1;
    auto pc=PIPE(i_pipe_exu__DOT__pc_curr_ff);
    static unsigned prev=0;
    static FILE *ft=fopen(getenv("TCM_TIMING_TRACE"),"w");
    if (!ft) std::exit(7);
    if (t==1) fprintf(ft,"cycle,state,ss,pbuf,pc,ret,exc,core_req,ack,tcm_req,width,rd,wr,addr,webb,datab,resp,qb,shift,no_commit,dcsr_step,dcsr_cause,tmreq,ebreak,hartstate\n");
    if ((st!=prev && (st==1 || prev==1)) || TOP(tcm_dmem_req) || TOP(tcm_dmem_resp)
        || (st==1 && (pc>>16==0xf000 || pc==0xffffff80))) {
        fprintf(ft,"%llu,%u,%u,%u,%08x,%u,%u,%u,%u,%u,%u,%u,%u,%08x,%x,%08x,%u,%08x,%u,%u,%u,%u,%u,%u,%u\n", t,st,ss,pb,pc,
            PIPE(instret),PIPE(i_pipe_exu__DOT__exu_exc_req),TOP(core_dmem_req),TOP(i_dmem_router__DOT__sel_req_ack),
            TOP(tcm_dmem_req),TOP(core_dmem_width),TCM(dmem_rd),TCM(dmem_wr),
            PIPE(i_pipe_tdu__DOT____VdfgTmp_h2019cd74__0),TCM(dmem_byteen),TCM(dmem_writedata),
            TOP(tcm_dmem_resp),TCM(dmem_rdata_local),TCM(dmem_rdata_shift_reg), PIPE(exu_no_commit),
            HDU(csr_dcsr_step), HDU(csr_dcsr_cause), HDU(dmode_cause_tmreq), HDU(dmode_cause_ebreak),
            TOP(i_core_top__DOT__dm_hart_status)&3);
        fflush(ft);
    }
    prev=st;
#undef TOP
#undef PIPE
#undef HDU
#undef TCM
