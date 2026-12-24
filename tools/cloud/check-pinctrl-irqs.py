#!/usr/bin/env python3
"""H700 guest: compare named IRQ registrations, not Linux IRQ numbers.

Uses the existing synthetic boot-order fixture, both panel DTBs, and the
same 3 bus speeds. Registration is not an interrupt stimulus or wake test.
"""
import argparse
from collections import Counter, defaultdict
import gzip
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import statistics
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("boot_order", HERE / "check-boot-order.py")
boot_order = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot_order)

EXTRA_INIT = r'''
static int line(const char *dir, const char *attr, char *out, size_t size)
{
    char path[512];
    int n = snprintf(path, sizeof path, "%s/%s", dir, attr);
    if (n < 0 || (size_t)n >= sizeof path) return 0;
    FILE *f = fopen(path, "r");
    if (!f) return 0;
    int ok = fgets(out, size, f) != NULL;
    fclose(f);
    if (ok) out[strcspn(out, "\r\n")] = 0;
    return ok;
}
static void named_irqs(void)
{
    DIR *d = opendir("/sys/kernel/irq");
    struct dirent *e;
    int total=0, sunxi=0;
    while (d && (e=readdir(d))) {
        if (e->d_name[0]<'0' || e->d_name[0]>'9') continue;
        char dir[256], action[512], chip[128], hw[64], type[64], wake[64];
        snprintf(dir,sizeof dir,"/sys/kernel/irq/%.40s",e->d_name);
        if (!line(dir,"chip_name",chip,sizeof chip)) continue;
        total++;
        if (strstr(chip,"sunxi_pio")) sunxi++;
        if (!line(dir,"actions",action,sizeof action) || !*action) continue;
        if (!line(dir,"hwirq",hw,sizeof hw)) strcpy(hw,"?");
        if (!line(dir,"type",type,sizeof type)) strcpy(type,"?");
        if (!line(dir,"wakeup",wake,sizeof wake)) strcpy(wake,"?");
        printf("IRQ\t%s\t%s\t%s\t%s\t%s\n",action,chip,hw,type,wake);
    }
    if (d) closedir(d);
    for (int i=0;i<5;i++) {
        char dir[128], wake[64];
        snprintf(dir,sizeof dir,"/sys/class/input/input%d/device/power",i);
        printf("WAKE input%d %s\n",i,line(dir,"wakeup",wake,sizeof wake)?wake:"absent");
    }
    puts("IRQ_COUNTS");
    printf("IRQ_TOTAL %d %d\n",total,sunxi);
}
'''
INIT=boot_order.INIT.replace("int main(void)",EXTRA_INIT+"\nint main(void)").replace(
    "    int n = klogctl", "    named_irqs();\n    int n = klogctl")
# From the pinned driver/DT, not numeric virqs.
EXPECTED = {
    "GPIO DPAD-UP","GPIO DPAD-DOWN","GPIO DPAD-LEFT","GPIO DPAD-RIGHT",
    "GPIO BTN-A","GPIO BTN-B","GPIO BTN-X","GPIO BTN-Y",
    "BTN_SELECT","BTN_START","GPIO BTN_F","BTN_THUMBL","BTN_THUMBR",
    "GPIO BTN_TR","GPIO BTN_TR2","GPIO BTN_TL","GPIO BTN_TL2",
    "Key Volume Up","Key Volume Down","Lid Switch","4020000.mmc cd",
    "4022000.mmc cd","hp-det","axp717_irq_chip","axp20x-pek-dbr","axp20x-pek-dbf",
}
def parse(text):
    rows=[tuple(x.split("\t")[1:]) for x in text.splitlines() if x.startswith("IRQ\t")]
    assert rows and all(len(x)==5 for x in rows), "IRQ sysfs inventory unavailable"
    counts=re.findall(r"^IRQ_TOTAL (\d+) (\d+)$",text,re.M)
    assert len(counts)==1 and int(counts[0][1])>0, "sunxi IRQ inventory unavailable"
    wake=dict(re.findall(r"^WAKE (\S+) (\S+)$",text,re.M))
    assert len(wake)==5, "wake inventory unavailable"
    nodes=dict(re.findall(r"^NODE (\S+) (\S+)$",text,re.M))
    times = {}
    for label, pattern in boot_order.MARKS.items():
        hit=re.search(rf"\[ *([\d.]+)\][^\n]*{pattern}",text)
        if hit: times[label]=float(hit[1])*1000
    return Counter(rows), tuple(map(int,counts[0])), wake, nodes, times

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("qemu","dtb","revised_dtb","control","candidate"):
        p.add_argument(name,type=lambda x:Path(x).resolve())
    a=p.parse_args()
    wanted={}
    for line in boot_order.TABLE.read_text().splitlines():
        if line.startswith("device "):
            _,name,path,_=line.split()
            wanted[name[1:] if name[0]=="c" else name]=path
    wanted.update(boot_order.EXTRA)
    with tempfile.TemporaryDirectory(prefix="bird-pinctrl-irqs-") as temp:
        w=Path(temp)
        (w/"init.c").write_text(INIT)
        subprocess.run([os.environ.get("CC","aarch64-linux-gnu-gcc"),"-O2","-static",
                        "-o",w/"init",w/"init.c"],check=True)
        archive=subprocess.run(["cpio","--quiet","-o","-H","newc"],input=b"init\n",
                               cwd=w,stdout=subprocess.PIPE,check=True).stdout
        (w/"initrd").write_bytes(gzip.compress(archive))
        with (w/"card").open("wb") as f: f.truncate(64<<20)
        missing=set(); all_names=set(); count_rows=[]; timing=defaultdict(list)
        for dtb in (a.dtb,a.revised_dtb):
            for slow in boot_order.SLOW:
                for trial in range(3):
                    control=parse(boot_order.boot(a.qemu,dtb,a.control,w,slow))
                    candidate=parse(boot_order.boot(a.qemu,dtb,a.candidate,w,slow))
                    for label,data in (("control",control),("candidate",candidate)):
                        for key,path in wanted.items():
                            assert data[3].get(key,"").startswith(path),(label,dtb.name,slow,key,data[3].get(key))
                    assert control[0]==candidate[0],(dtb.name,slow,"IRQ difference",control[0]-candidate[0],candidate[0]-control[0])
                    assert control[2]==candidate[2],(dtb.name,slow,"wake difference",control[2],candidate[2])
                    assert control[3]==candidate[3],(dtb.name,slow,"device map difference",boot_order.inventory_differences(control[3],candidate[3]))
                    assert candidate[1][1]<control[1][1],"no descriptor reduction"
                    if slow==5:
                        for label,data in (("control",control),("candidate",candidate)):
                            for mark,value in data[4].items(): timing[(dtb.name,label,mark)].append(value)
                    names={n for row in control[0] for n in row[0].split(",")}
                    all_names.update(names); missing.update(EXPECTED-names)
                    count_rows.append((control[1],candidate[1]))
                    print(dtb.name,slow,trial,"IRQ counts total/sunxi",control[1],candidate[1],
                          "named rows",sum(control[0].values()),"wake",control[2],flush=True)
        print("Observed expected names",sorted(EXPECTED&all_names))
        print("Expected but not represented in every control",sorted(missing))
        print("PASS matched named registrations and wake attributes; not physical delivery or suspend")
        print("Matched total/sunxi count pairs",sorted(set(count_rows)))
        for (panel,label,mark),samples in sorted(timing.items()):
            print("emulated median ms",panel,label,mark,round(statistics.median(samples)))
        assert not missing, "required named registration coverage missing from baseline"
if __name__=="__main__": main()
