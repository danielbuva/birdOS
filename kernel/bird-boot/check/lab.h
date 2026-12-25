/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * For trials from memory only (build.sh with "lab" as the sector). bird-boot then
 * reads a copy of BIRD that lies in one file on the data partition, and the
 * U-Boot behind it from the same file. uboot-fast/jump/trial.py writes that file
 * and puts its place on the card here. It never goes into a loader file.
 */
#ifndef BIRD_LAB_H
#define BIRD_LAB_H
extern const char lab_places[];		/* lab.c */
unsigned int lab_place(int which);
#define FIRST		lab_place(0)
#define UBOOT_SECTOR	lab_place(1)
#define SELECTOR	"/trial.con"
#define SPARE		"/spare.con"
#endif
