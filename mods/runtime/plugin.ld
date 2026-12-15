OUTPUT_ARCH(aarch64)
ENTRY(qol_init)
PHDRS {
  text PT_LOAD FLAGS(5);
  ro PT_LOAD FLAGS(4);
  data PT_LOAD FLAGS(6);
  dynamic PT_DYNAMIC FLAGS(6);
}
SECTIONS {
  . = 0;
  .text : {
    LONG(0) LONG(mod0)
    mod0 = .;
    LONG(0x30444f4d) LONG(_DYNAMIC - mod0)
    LONG(bss_start - mod0) LONG(bss_end - mod0)
    LONG(0) LONG(0) LONG(module_object - mod0)
    *(.text .text.*)
    KEEP(*(.qol_slots))
  } :text
  .plt : { *(.plt .plt.*) } :text
  . = ALIGN(0x1000);
  .rodata : { *(.rodata .rodata.*) } :ro
  .dynsym : { *(.dynsym) } :ro
  .dynstr : { *(.dynstr) } :ro
  .hash : { *(.hash) } :ro
  .rela.dyn : { *(.rela.dyn) } :ro
  .rela.plt : { *(.rela.plt) } :ro
  . = ALIGN(0x1000);
  .dynamic : { *(.dynamic) } :data :dynamic
  .got : { *(.got .got.plt) } :data
  .data : { *(.data .data.*) } :data
  .bss (NOLOAD) : {
    bss_start = .;
    *(.bss .bss.* COMMON)
    . = ALIGN(16);
    module_object = .;
    . += 0x100;
    bss_end = .;
  } :data
  /DISCARD/ : { *(.comment .eh_frame* .note*) }
}
