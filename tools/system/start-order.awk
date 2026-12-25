# Lay a program out by use: what a start runs in one stretch before all other code.
# awk -f start-order.awk LIST SCRIPT >start.ld, where SCRIPT is what the linker prints with
# --verbose. A line of LIST is a function, or an object file, also one in a library, whose code
# belongs there whole, or "file.o later" for constants that no start needs. The program needs
# -ffunction-sections. A name that it lacks changes nothing. The sections .start and .later
# stay in the finished file, where start-blocks.py finds them.
FNR == NR {
    if ($1 == "" || $1 ~ /^#/) next
    if ($2 == "later") later = later "    */" $1 "(.rodata .rodata.*)\n"
    else if ($1 ~ /\.o$/) start = start "    */" $1 "(.text .text.*)\n    *:" $1 "(.text .text.*)\n"
    else start = start "    *(.text." $1 " .text." $1 ".*)\n"
    next
}
/^=====/ { inside = !inside; next }
!inside { next }
/^  \.text  *:/ {
    printf "  .start :\n  {\n    *(.text.startup .text.startup.*)\n%s  }\n", start
    placed++
}
/^  \.rodata  *:/ && later {
    printf "  .later :\n  {\n%s  }\n", later
}
{ print }
END { if (placed != 1) { print "start-order: no place for the code" >"/dev/stderr"; exit 1 } }
