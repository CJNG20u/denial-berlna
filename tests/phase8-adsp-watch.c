// SPDX-License-Identifier: GPL-2.0-only
/* Compile the actual P8-1T-ADSP read-only GPIO2 watch against an isolated
 * byte array. No SPMI write function exists here, so any write fails to build.
 */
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
static struct spmi_device pmk, tgt;
static u8 regs[65536];
static int reads, fail_at, wrong, cases;
static int changed, after, stopped, limit, snapshot, unavailable;
static char last[200];
#define ADC_APP_SID 0x40
#define ADC5_USR_DIG_PARAM 0x42
#define of_machine_is_compatible(s) (wrong != 1 && !strcmp(s,"motorola,berlna"))
#define of_device_is_compatible(n,s) (!strcmp(n,s))
#define dev_info(d,...) do { (void)(d); \
	snprintf(last,sizeof(last),__VA_ARGS__); \
	changed += !!strstr(last,"gpio2 changed"); \
	after += !!strstr(last,"gpio2 after-change"); \
	stopped += !!strstr(last,"watch stopped rc="); \
	limit += !!strstr(last,"rc=limit"); \
	snapshot += !!strstr(last,"gpio2 type="); \
	unavailable += !!strstr(last,"unavailable"); } while (0)
static int adc5_read(struct adc5_chip *a,int reg,u8 *p,int n)
{
	assert(a && ((reg==0x40 && n==1) || (reg==0x42 && n==4)));
	memset(p,0,n);
	return 0;
}
static struct spmi_device *spmi_find_device_by_of_node(const char *n)
{
	assert(n==pmk.dev.of_node);
	return &pmk;
}
static struct spmi_device *spmi_device_alloc(int ctrl)
{
	assert(ctrl==42);
	return &tgt;
}
static int puts_target;
#define spmi_device_put(p) ((void)((p)==&tgt && puts_target++))
static int spmi_ext_register_readl(struct spmi_device *t,int addr,u8 *buf,int len)
{
	assert(t==&tgt && t->usid==3);
	assert((addr==0x8904 && len==2) ||
	       ((addr==0x8940 || addr==0x8942 || addr==0x8946) && len==1));
	if (++reads==fail_at) return -EIO;
	memcpy(buf,regs+addr,len);
	return 0;
}
#include "berlna-adc-diag.h"

static struct device child;
static struct adc5_channel_prop props[1]={{3,0x4b}};
static struct adc5_chip adc;
static struct adc5_channel_prop ch34b={3,0x4b}, ch044={0,0x44};

static void reset(int mismatch)
{
	berlna_gpio2=NULL;
	memset(berlna_gpio2_last,0,sizeof(berlna_gpio2_last));
	berlna_gpio2_changes=berlna_gpio2_after=0;
	reads=fail_at=puts_target=0;
	changed=after=stopped=limit=snapshot=unavailable=0;
	wrong=mismatch;
	child=(struct device){&pmk.dev,"qcom,spmi-adc7"};
	adc=(struct adc5_chip){.dev=&child,.base=0x3100,.nchannels=1,.chan_props=props};
	pmk.dev.of_node="qcom,pmk8350"; pmk.usid=0; pmk.ctrl=42;
	regs[0x8904]=0x10; regs[0x8905]=0x11; regs[0x8940]=0;
	regs[0x8942]=4; regs[0x8946]=0x80;
	berlna_adc_probe_snapshot(&adc);
	cases++;
}

static void sample(struct adc5_channel_prop *p,int ret,u16 raw)
{
	berlna_adc_sample(&adc,p,ret,1,&raw);
}

int main(void)
{
	/* Unchanged pin: reads every 34b sample, logs nothing, keeps the device. */
	reset(0);
	assert(snapshot==1 && berlna_gpio2==&tgt && !puts_target);
	for (int i=0;i<20;i++) sample(&ch34b,0,3197);
	assert(!changed && !after && !stopped && reads==4+20*3);

	/* Owner firmware removes the sink: one change line, two later codes. */
	regs[0x8942]=5;
	sample(&ch34b,0,3197);
	assert(changed==1 && strstr(last,"type=10 subtype=11 mode=00 pull=05 enable=80 raw=3197"));
	sample(&ch34b,0,7180); sample(&ch34b,0,7190); sample(&ch34b,0,7200);
	assert(after==2 && changed==1 && !stopped);

	/* Other channels and failed conversions never touch GPIO2. */
	int r=reads;
	sample(&ch044,0,7104); sample(&ch34b,-ETIMEDOUT,0);
	assert(reads==r);

	/* Mode change into analog pass-through is reported, not interpreted. */
	regs[0x8940]=3;
	sample(&ch34b,0,7210);
	assert(changed==2 && strstr(last,"mode=03 pull=05"));

	/* A read failure stops the watch for good: no further SPMI access. */
	for (int at=1;at<=4;at++) {
		reset(0);
		regs[0x8942]=5;
		fail_at=reads+at;
		sample(&ch34b,0,3197);
		assert(stopped==1 && !changed);
		r=reads;
		sample(&ch34b,0,3197);
		assert(reads==r);
	}

	/* An oscillating pin hits the limit and stops (rc= blocks admission). */
	reset(0);
	for (int i=0;i<12;i++) { regs[0x8942]=i&1 ? 4 : 5; sample(&ch34b,0,5000); }
	assert(changed==9 && limit==1 && stopped==1);
	r=reads;
	sample(&ch34b,0,5000);
	assert(reads==r);

	/* Probe refusals leave the watch disarmed and release the device. */
	for (int w=1;w<=3;w++) {
		reset(0);
		berlna_gpio2=NULL;
		reset(w==1 ? 1 : 0);
		if (w==2) { berlna_gpio2=NULL; regs[0x8904]=0x11; reads=0; berlna_adc_probe_snapshot(&adc); }
		if (w==3) { berlna_gpio2=NULL; fail_at=reads+3; berlna_adc_probe_snapshot(&adc); }
		if (w==1) assert(!berlna_gpio2 && !snapshot);
		else assert(!berlna_gpio2 && puts_target);
		r=reads;
		sample(&ch34b,0,3197);
		assert(reads==r && !changed);
	}
	printf("PASS %d ADSP GPIO2 watch cases (read-only, no SPMI write symbol)\n",cases);
	return 0;
}
