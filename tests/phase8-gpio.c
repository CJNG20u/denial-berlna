// SPDX-License-Identifier: GPL-2.0-only
/* Compile the actual GPIO variant probe against an isolated byte array. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16;
struct device { struct device *parent; const char *of_node; };
struct spmi_device { struct device dev; int usid, ctrl; };
struct adc5_channel_prop { int sid, channel; };
struct adc5_chip {
	struct device *dev;
	int base;
	bool berlna_diag;
	u8 berlna_count[4];
	unsigned int nchannels;
	struct adc5_channel_prop *chan_props;
};
static struct spmi_device pmk, target;
static u8 regs[65536];
static int stage, fail, corrupt, writes, verified, unavailable, cases, wrong;
#define ADC_APP_SID 0x40
#define ADC5_USR_DIG_PARAM 0x42
#define of_machine_is_compatible(s) (wrong != 1 && !strcmp(s,"motorola,berlna"))
#define of_device_is_compatible(n,s) (!strcmp(n,s))
#define dev_info(d,...) do { char line[200]; \
	snprintf(line,sizeof(line),__VA_ARGS__); \
	verified += !!strstr(line,"gpio2 verified"); \
	unavailable += !!strstr(line,"unavailable"); } while (0)
static int adc5_read(struct adc5_chip *a,int reg,u8 *p,int n)
{
	assert(a && ((reg==0x40 && n==1) || (reg==0x42 && n==4)));
	memset(p,0,n);
	return ++stage==fail ? -EIO : 0;
}
static struct spmi_device *spmi_find_device_by_of_node(const char *n)
{
	assert(n==pmk.dev.of_node);
	return wrong==2 ? NULL : &pmk;
}
static struct spmi_device *spmi_device_alloc(int ctrl)
{
	assert(ctrl==42);
	return wrong==3 ? NULL : &target;
}
#define spmi_device_put(p) ((void)(p))
static int spmi_ext_register_readl(struct spmi_device *t,int addr,u8 *buf,int len)
{
	assert(t==&target && t->usid==3);
	assert((addr==0x8904 && len==2) ||
	       ((addr==0x8940 || addr==0x8942 || addr==0x8946) && len==1));
	if (++stage==fail) return -EIO;
	memcpy(buf,regs+addr,len);
	if (corrupt==stage) buf[0]^=1;
	if (corrupt==-stage) buf[1]^=1;
	return 0;
}
static int spmi_ext_register_writel(struct spmi_device *t,int addr,const u8 *p,int len)
{
	assert(t==&target && t->usid==3 && addr==0x8942 && len==1);
	assert(regs[addr]==4 && *p==5 && !writes && stage==7);
	writes++;
	if (++stage==fail) return -EACCES;
	regs[addr]=*p;
	return 0;
}
#include "berlna-adc-diag.h"
static void check(int mismatch,int error,int altered,int expect_writes,int ok)
{
	struct device child={&pmk.dev,"qcom,spmi-adc7"};
	struct adc5_channel_prop props[2]={{3,0x4b},{3,0x4b}};
	struct adc5_chip adc={.dev=&child,.base=0x3100,.nchannels=1,.chan_props=props};
	wrong=mismatch; fail=error; corrupt=altered;
	stage=writes=verified=unavailable=0;
	pmk.dev.of_node="qcom,pmk8350";
	pmk.usid=0; pmk.ctrl=42;
	regs[0x8904]=0x10; regs[0x8905]=0x11; regs[0x8940]=0;
	regs[0x8942]=4; regs[0x8946]=0x80;
	switch (wrong) {
	case 4: pmk.usid=1; break;
	case 5: child.of_node="other"; break;
	case 6: pmk.dev.of_node="other"; break;
	case 7: adc.base++; break;
	case 8: props[0].sid=1; break;
	case 9: props[0].channel=0x44; break;
	case 10: adc.nchannels=2; break;
	case 11: regs[0x8942]=0x84; break;
	case 12: regs[0x8905]=0x10; break;
	}
	berlna_adc_probe_snapshot(&adc);
	assert(writes==expect_writes && verified==ok);
	assert(!ok || (stage==12 && !unavailable && regs[0x8942]==5));
	assert(!error || unavailable);
	cases++;
}
int main(void)
{
	(void)berlna_adc_sample;
	check(0,0,0,1,1);
	for (int i=1;i<=12;i++) check(i,0,0,0,0);
	for (int i=1;i<=12;i++) check(0,i,0,i>=8,0);
	for (int i=3;i<=12;i++) if (i!=8) check(0,0,i,i>8,0);
	check(0,0,-3,0,0);
	check(0,0,-10,1,0);
	printf("PASS %d GPIO probe cases\n",cases);
}
