// Models of the vendor blocks for a zero-delay simulation of the converted core.
module altsyncram #(parameter
 address_aclr_a=0,address_aclr_b=0,address_reg_b=0,byte_size=8,byteena_reg_b=0,clock_enable_input_a=0,clock_enable_input_b=0,
 clock_enable_output_a=0,clock_enable_output_b=0,indata_reg_b=0,init_file=0,init_file_layout=0,intended_device_family=0,lpm_type=0,lpm_hint=0,
 numwords_a=1,numwords_b=1,operation_mode=0,outdata_aclr_a=0,outdata_aclr_b=0,outdata_reg_a=0,outdata_reg_b=0,power_up_uninitialized=0,
 ram_block_type=0,rdcontrol_reg_b=0,read_during_write_mode_mixed_ports=0,read_during_write_mode_port_a=0,read_during_write_mode_port_b=0,
 widthad_a=1,widthad_b=1,width_a=1,width_b=1,width_byteena_a=1,width_byteena_b=1,wrcontrol_wraddress_reg_b=0)
 (input [widthad_a-1:0] address_a,input [widthad_b-1:0] address_b,input [width_byteena_a-1:0] byteena_a,input [width_byteena_b-1:0] byteena_b,
  input clock0,clock1,clocken0,clocken1,clocken2,clocken3,aclr0,aclr1,addressstall_a,addressstall_b,input [width_a-1:0] data_a,input [width_b-1:0] data_b,
  input rden_a,rden_b,wren_a,wren_b,output [width_a-1:0] q_a,output [width_b-1:0] q_b);
 localparam W = (width_a<width_b)?width_a:width_b, RA=width_a/W, RB=width_b/W;
 localparam LA=$clog2(RA), LB=$clog2(RB), D=(numwords_a*RA>numwords_b*RB)?numwords_a*RA:numwords_b*RB, AW=(widthad_a+LA>widthad_b+LB)?widthad_a+LA:widthad_b+LB;
 localparam BC = (address_reg_b=="CLOCK1");
 localparam BP = (operation_mode=="BIDIR_DUAL_PORT");
 reg [W-1:0] mem[0:(1<<AW)-1] /*verilator public_flat_rw*/;
 reg [31:0] wcnt[0:(1<<AW)-1]; reg [31:0] cnta=100; always @(posedge cka) cnta<=cnta+1; reg [31:0] mq=99999; reg stale=0;
 integer i; initial for(i=0;i<(1<<AW);i=i+1) mem[i]=0;
 wire cka=clock0, ckb=BC?clock1:clock0;
 wire ea=(clock_enable_input_a=="BYPASS")?1'b1:clocken0, eb=(clock_enable_input_b=="BYPASS")?1'b1:(BC?clocken1:clocken0);
 reg [width_a-1:0] qa=0, qa1=0; reg [width_b-1:0] qb=0, qb1=0; integer k,j;
 always @(posedge cka) if(ea) begin
  for(k=0;k<RA;k=k+1) begin
   qa[k*W +: W] <= mem[(AW)'(address_a)*(AW)'(RA)+(AW)'(k)];
   if(wren_a) for(j=0;j<W;j=j+1) if(width_byteena_a==1 || byteena_a[((k*W+j)/byte_size)%width_byteena_a]) begin mem[(AW)'(address_a)*(AW)'(RA)+(AW)'(k)][j] <= data_a[k*W+j]; qa[k*W+j] <= data_a[k*W+j]; end
  if(wren_a) wcnt[(AW)'(address_a)*(AW)'(RA)] <= cnta+1;
  end
  end
 always @(posedge ckb) if(eb) begin
  for(k=0;k<RB;k=k+1) begin
   qb[k*W +: W] <= mem[(AW)'(address_b)*(AW)'(RB)+(AW)'(k)];
   if(k==0) mq <= (wren_a && ea && address_a==address_b) ? 0 : cnta+1-wcnt[(AW)'(address_b)*(AW)'(RB)];
   if(BP && wren_b) for(j=0;j<W;j=j+1) if(width_byteena_b==1 || byteena_b[((k*W+j)/byte_size)%width_byteena_b]) begin mem[(AW)'(address_b)*(AW)'(RB)+(AW)'(k)][j] <= data_b[k*W+j]; qb[k*W+j] <= data_b[k*W+j]; end
  end
  end
 always @(posedge cka) qa1<=qa; always @(posedge ckb) qb1<=qb;
 assign q_a=(outdata_reg_a=="UNREGISTERED")?qa:qa1, q_b=(outdata_reg_b=="UNREGISTERED")?qb:qb1;
endmodule
module altdpram #(parameter indata_aclr=0,indata_reg=0,intended_device_family=0,lpm_type=0,lpm_hint=0,outdata_aclr=0,outdata_reg=0,ram_block_type=0,rdaddress_aclr=0,rdaddress_reg=0,
 rdcontrol_aclr=0,rdcontrol_reg=0,read_during_write_mode_mixed_ports=0,width=1,widthad=1,width_byteena=1,wraddress_aclr=0,wraddress_reg=0,wrcontrol_aclr=0,wrcontrol_reg=0,
 byte_size=8,use_eab=0,maximum_depth=0,numwords=0)
 (input aclr,input [width_byteena-1:0] byteena,input inclock,inclocken,outclock,outclocken,input rdaddressstall,wraddressstall,rden,sclr,input wren,input [width-1:0] data,input [widthad-1:0] wraddress,rdaddress,output [width-1:0] q);
 reg [width-1:0] mem[0:(1<<widthad)-1]; integer i; initial for(i=0;i<(1<<widthad);i=i+1) mem[i]=0;
 always @(posedge inclock) if(wren) mem[wraddress]<=data;
 assign q=mem[rdaddress];
endmodule
module altddio_out #(parameter extend_oe_disable="",intended_device_family="",invert_output="",lpm_hint="",lpm_type="",oe_reg="",power_up_high="",width=1)
 (input datain_h,datain_l,outclock,output dataout,input aclr,aset,oe,outclocken,sclr,sset);
 assign dataout = 1'b0;
endmodule
