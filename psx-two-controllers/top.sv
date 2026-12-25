// The whole converted core with the real SDRAM controller, a functional chip and a functional DDR3.
module top(input clk1x,clk2x,clk3x,clkcap,clkvid,input reset_in,input init,input isPal,input [1:0] region,
 input dl_wr,input [26:0] dl_addr,input [31:0] dl_data,input dl_active,output dl_ready,
 output hs,vs,hbl,vbl,ce_pix,output [7:0] r,g,b,output [10:0] DisplayWidth,output [9:0] DisplayHeight,output video_isPal);
 // reset as PSX.sv makes it
 reg reset=1; always @(posedge clk1x) reset <= reset_in | dl_active;
 wire sdr_refresh /*verilator public_flat_rd*/; wire [31:0] din /*verilator public_flat_rd*/,dout32 /*verilator public_flat_rd*/; wire [24:0] adr /*verilator public_flat_rd*/; wire [1:0] cntDMA /*verilator public_flat_rd*/; wire [3:0] be /*verilator public_flat_rd*/; wire rnw /*verilator public_flat_rd*/,ena /*verilator public_flat_rd*/,dma /*verilator public_flat_rd*/,cache /*verilator public_flat_rd*/; wire rack /*verilator public_flat_rd*/,wack /*verilator public_flat_rd*/;
 wire [22:0] fadr; wire [31:0] fdata; wire fempty,fread; wire [3:0] cwr; wire [31:0] cdata; wire [7:0] caddr; wire dwr,drp; wire [31:0] ddata;
 wire BUSY; wire [7:0] BC; wire [28:0] DA; reg [63:0] DO; reg DR; wire DRD,DWE; wire [63:0] DDI; wire [7:0] DBE;
 wire [20:0] cha; wire chrnw; wire [3:0] chbe; wire [31:0] chd; wire chena; wire [31:0] chq; wire ch3done;
 assign dl_ready=ch3done;
 psx_mister psx(.clk1x(clk1x),.clk2x(clk2x),.clk3x(clk3x),.clkvid(clkvid),.reset(reset),.pause(1'b0),.hps_busy(1'b0),.loadExe(1'b0),
  .exe_initial_pc(0),.exe_initial_gp(0),.exe_load_address(0),.exe_file_size(0),.exe_stackpointer(0),.fastboot(1'b0),.ram8mb(1'b0),.TURBO_MEM(1'b0),.TURBO_COMP(1'b0),.TURBO_CACHE(1'b0),.TURBO_CACHE50(1'b0),
  .REPRODUCIBLEGPUTIMING(1'b0),.INSTANTSEEK(1'b0),.FORCECDSPEED(3'd0),.LIMITREADSPEED(1'b0),.IGNORECDDMATIMING(1'b0),.ditherOff(1'b0),.interlaced480pHack(1'b0),.showGunCrosshairs(1'b0),.enableNeGconRumble(1'b0),
  .fpscountOn(1'b0),.cdslowOn(1'b0),.testSeek(1'b0),.pauseOnCDSlow(1'b1),.errorOn(1'b0),.LBAOn(1'b0),.PATCHSERIAL(1'b0),.noTexture(1'b0),.textureFilter(2'd0),.textureFilterStrength(2'd0),.textureFilter2DOff(1'b0),
  .dither24(1'b0),.render24(1'b0),.drawSlow(1'b0),.syncVideoOut(1'b0),.syncInterlace(1'b0),.rotate180(1'b0),.fixedVBlank(1'b0),.vCrop(2'd0),.hCrop(1'b0),.SPUon(1'b1),.SPUIRQTrigger(1'b0),.SPUSDRAM(1'b0),.REVERBOFF(1'b0),
  .REPRODUCIBLESPUDMA(1'b0),.WIDESCREEN(2'd0),.oldGPU(1'b0),.biosregion(region),.ram_dataRead32(dout32),.ram_done(rack|wack),.ram_dmafifo_read(fread),.cache_wr(cwr),.cache_data(cdata),.cache_addr(caddr),.dma_wr(dwr),
  .dma_reqprocessed(drp),.dma_data(ddata),.DDRAM_BUSY(BUSY),.DDRAM_DOUT(DO),.DDRAM_DOUT_READY(DR),.region(region),.hasCD(1'b0),.LIDopen(1'b0),.fastCD(1'b0),.trackinfo_data(0),.trackinfo_addr(0),.trackinfo_write(1'b0),
  .cd_hps_ack(1'b0),.cd_hps_write(1'b0),.cd_hps_data(0),.spuram_dataRead(0),.spuram_done(1'b0),.memcard1_load(1'b0),.memcard2_load(1'b0),.memcard_save(1'b0),.memcard1_mounted(1'b0),.memcard1_available(1'b0),.memcard1_ack(1'b0),
  .memcard1_write(1'b0),.memcard1_addr(0),.memcard1_dataIn(0),.memcard2_mounted(1'b0),.memcard2_available(1'b0),.memcard2_ack(1'b0),.memcard2_write(1'b0),.memcard2_addr(0),.memcard2_dataIn(0),.videoout_on(1'b1),.isPal(isPal),
  .pal60(1'b0),.DSAltSwitchMode(1'b0),.PadPortEnable1(1'b1),.PadPortDigital1(1'b1),.PadPortEnable2(1'b1),.PadPortDigital2(1'b1),.multitap(1'b0),.snacPort1(1'b0),.snacPort2(1'b0),.irq10Snac(1'b0),.actionNextSnac(1'b0),.receiveValidSnac(1'b0),
  .ackSnac(1'b0),.snacMC(1'b0),.receiveBufferSnac(0),.increaseSSHeaderCount(1'b0),.save_state(1'b0),.load_state(1'b0),.savestate_number(0),.rewind_on(1'b0),.rewind_active(1'b0),.cheat_clear(1'b0),.cheats_enabled(1'b0),.cheat_on(1'b0),
  .cheat_in(0),.Cheats_BusReadData(chq),.Cheats_BusDone(ch3done),
  .ram_refresh(sdr_refresh),.ram_dataWrite(din),.ram_Adr(adr),.ram_cntDMA(cntDMA),.ram_be(be),.ram_rnw(rnw),.ram_ena(ena),.ram_dma(dma),.ram_cache(cache),.ram_dmafifo_adr(fadr),.ram_dmafifo_data(fdata),.ram_dmafifo_empty(fempty),
  .DDRAM_BURSTCNT(BC),.DDRAM_ADDR(DA),.DDRAM_RD(DRD),.DDRAM_DIN(DDI),.DDRAM_BE(DBE),.DDRAM_WE(DWE),.hsync(hs),.vsync(vs),.hblank(hbl),.vblank(vbl),.DisplayWidth(DisplayWidth),.DisplayHeight(DisplayHeight),.video_ce(ce_pix),
  .video_r(r),.video_g(g),.video_b(b),.video_isPal(video_isPal),.Cheats_BusAddr(cha),.Cheats_BusRnW(chrnw),.Cheats_BusByteEnable(chbe),.Cheats_BusWriteData(chd),.Cheats_Bus_ena(chena));
 // SDRAM
 wire [15:0] DQ; wire [12:0] A; wire [1:0] BA; wire cs,we,ras,cas; reg [15:0] q=0;
 sdram sdram(.SDRAM_DQ(DQ),.SDRAM_A(A),.SDRAM_BA(BA),.SDRAM_nCS(cs),.SDRAM_nWE(we),.SDRAM_nRAS(ras),.SDRAM_nCAS(cas),.SDRAM_EN(1'b1),.init(init),.clk(clk3x),.clk_capture(clkcap),.clk_base(clk1x),.refreshForce(sdr_refresh),
  .ch1_addr({2'b0,adr}),.ch1_din(16'd0),.ch1_dout32(dout32),.ch1_req(ena&rnw),.ch1_rnw(1'b1),.ch1_dma(dma),.ch1_cntDMA(cntDMA),.ch1_cache(cache),.ch1_ready(rack),.cache_wr(cwr),.cache_data(cdata),.cache_addr(caddr),.dma_wr(dwr),
  .dma_reqprocessed(drp),.dma_data(ddata),.ch2_addr({2'b0,adr}),.ch2_din(din),.ch2_req(ena&~rnw),.ch2_rnw(1'b0),.ch2_be(be),.ch2_ready(wack),
  .ch3_addr(dl_active?dl_addr:{6'd0,cha}),.ch3_din(dl_active?dl_data:chd),.ch3_dout(chq),.ch3_req(dl_active?dl_wr:chena),.ch3_rnw(dl_active?1'b0:chrnw),.ch3_be(dl_active?4'hf:chbe),.ch3_ready(ch3done),
  .dmafifo_adr({4'd0,fadr}),.dmafifo_data(fdata),.dmafifo_empty(fempty),.dmafifo_read(fread));
 // chip: commands on clk3x's falling edge; the word of the pins is made late enough that the capture takes it in the clock the board does
 reg [15:0] mem[0:(1<<24)-1] /*verilator public_flat_rw*/; // 32 MB: address bits 24..1
 reg [12:0] row[0:3]; reg [3:0] open=0; integer bad /*verilator public_flat_rd*/ =0, nref /*verilator public_flat_rd*/ =0; reg [15:0] p[0:7]; integer i; reg [31:0] lastref=0, tick=0;
 wire [23:0] ca={BA,row[BA],A[8:0]}; // column bit 9 (byte address bit 25) is not kept
 always @(negedge clk3x) begin tick<=tick+1;
  for(i=0;i<7;i=i+1) p[i]<=p[i+1]; q<=p[0];
  if(!cs) case({ras,cas,we})
   3'b011: begin if(open[BA]) bad<=bad+1; open[BA]<=1; row[BA]<=A; end
   3'b101: begin if(!open[BA]) bad<=bad+1; p[2]<=mem[ca]; p[3]<=mem[{ca[23:1],~ca[0]}]; if(A[10]) open[BA]<=0; end
   3'b100: begin if(!open[BA]) bad<=bad+1; if(!A[11]) mem[ca][7:0]<=sdram.dq_out[7:0]; if(!A[12]) mem[ca][15:8]<=sdram.dq_out[15:8]; if(!sdram.dq_oe) bad<=bad+1; if(A[10]) open[BA]<=0; end
   3'b010: if(A[10]) open<=0; else open[BA]<=0;
   3'b001: begin nref<=nref+1; if(open!=0) bad<=bad+1; end
   default:;
  endcase
 end
 // the capture reads q
 assign DQ = q;
 // DDR3: 32 MB window, a word every clock after LAT clocks
 reg [63:0] ddr[0:(1<<22)-1] /*verilator public_flat_rw*/; integer dl=0, left=0; reg [21:0] da; reg pend=0; localparam LAT=12; assign BUSY = pend;
 initial begin DO=0; DR=0; end
 
 reg [31:0] busyfor=0; always @(posedge clk2x) begin busyfor<=BUSY?busyfor+1:0; if(busyfor==5000) $display("ddr stuck: left %0d dl %0d pend %0d",left,dl,pend); end
 always @(posedge clk2x) begin DR<=0;
  if(DWE && !BUSY) for(i=0;i<8;i=i+1) if(DBE[i]) ddr[DA[21:0]+22'(wb)][8*i +: 8]<=DDI[8*i +: 8];
  if(DRD && !BUSY) begin pend<=1; da<=DA[21:0]; left<=BC; dl<=LAT; end
  else if(pend) begin if(dl>0) dl<=dl-1; else begin DO<=ddr[da]; DR<=1; da<=da+1; left<=left-1; if(left==1) pend<=0; end end
  if(DWE && !BUSY) begin if(wleft==0) begin if(BC>1) begin wleft<=BC-1; wb<=1; end end else begin wleft<=wleft-1; wb<=(wleft==1)?0:wb+1; end end
 end
 integer wleft=0, wb=0;
endmodule
