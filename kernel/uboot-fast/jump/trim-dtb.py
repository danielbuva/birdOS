# trim-dtb.py PAYLOAD UBOOT_SIZE OUT: drop device nodes U-Boot proper does not need.
# Experiment on a finished payload. Linux gets its own device tree, unchanged.
# BL31 (2.12.0, sun50i_h616/sunxi_power.c) finds the PMIC in this tree by
# "x-powers,axp717", its "reg" and its parent bus. Without that node it has no
# PMIC, and PSCI power-off does not cut power. So the bus and the PMIC stay,
# without the regulators and supplies that BL31 does not read on this PMIC.
import subprocess as sp,sys,tempfile,os
d=open(sys.argv[1],'rb').read(); n=int(sys.argv[2]); n+=-n%8
t=tempfile.mktemp(dir=os.environ['TMPDIR'] if 'TMPDIR' in os.environ else None); open(t,'wb').write(d[n:])
drop=['/pmu','/battery','/gpio-keys-gamepad','/gpio-keys-volume','/leds','/opp-table-cpu','/regulator-vcc5v','/cpus/cpu@1','/cpus/cpu@2','/cpus/cpu@3','/thermal-zones','/sound','/binman','/__symbols__']
keep={'syscon@3000000','clock@3001000','watchdog@30090a0','pinctrl@300b000','mmc@4020000','serial@5000000','rtc@7000000','clock@7010000','interrupt-controller@3021000','pinctrl@7022000','i2c@7081400'}
soc=sp.check_output(['fdtget','-l',t,'/soc'],text=True).split()
drop+=['/soc/'+x for x in soc if x not in keep]
have=sp.check_output(['fdtget','-l',t,'/'],text=True).split()
for x in drop:
    if x.count('/')==1 and x[1:] not in have: continue
    sp.check_call(['fdtput','-r',t,x])
pmic='/soc/i2c@7081400/pmic@34'
for x in sp.check_output(['fdtget','-l',t,pmic],text=True).split(): sp.check_call(['fdtput','-r',t,pmic+'/'+x])
for x in sp.check_output(['fdtget','-p',t,pmic],text=True).split():
    if x not in ('compatible','reg'): sp.check_call(['fdtput','-d',t,pmic,x])
assert sp.check_output(['fdtget',t,pmic,'compatible'],text=True).strip()=='x-powers,axp717'
assert sp.check_output(['fdtget',t,pmic,'reg'],text=True).strip()=='52'
# children of the kept pin controllers that nothing kept refers to stay: they are cheap
b=sp.check_output(['dtc','-f','-q','-I','dtb','-O','dtb',t],stderr=sp.DEVNULL); os.unlink(t)
open(sys.argv[3],'wb').write(d[:n]+b); print('dtb',len(d)-n,'->',len(b),sorted(have))
