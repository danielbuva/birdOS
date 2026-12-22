// SPDX-License-Identifier: GPL-2.0
/*
 * A Mali-G31 that never draws, for tools/cloud/frame_path_guest.py.
 *
 * Same name, ioctls, memory and implicit fences as drivers/gpu/drm/panfrost,
 * so the unchanged Mesa driver, bird-kiosk and games run against it: buffers
 * are shmem pages a display without an IOMMU can't scan out, jobs run one at
 * a time and signal their fence after a set time. Pixels are never written.
 * It answers one question only: which buffer goes where. IDs are the ones C
 * reports (kernel/boot-logs/dmesg-C.txt).
 */
#include <linux/delay.h>
#include <linux/dma-fence.h>
#include <linux/dma-resv.h>
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/workqueue.h>
#include <drm/drm_drv.h>
#include <drm/drm_file.h>
#include <drm/drm_gem_shmem_helper.h>
#include <drm/drm_ioctl.h>
#include <drm/drm_syncobj.h>
#include <drm/drm_utils.h>
#include <uapi/drm/panfrost_drm.h>

static uint vertex_us = 200, fragment_us = 1000, afbc_features;
module_param(vertex_us, uint, 0644);
module_param(fragment_us, uint, 0644);
module_param(afbc_features, uint, 0644); /* 0: the GPU can compress */

struct stub_bo {
	struct drm_gem_shmem_object base;
	u64 va;
};

struct stub_job {
	struct work_struct work;
	struct dma_fence fence;
	uint us;
};

static struct workqueue_struct *gpu;
static DEFINE_SPINLOCK(fence_lock);
static atomic64_t next_va = ATOMIC64_INIT(32 << 20), seqno;
static u64 fence_context;

static struct drm_gem_object *stub_create_object(struct drm_device *dev, size_t size)
{
	struct stub_bo *bo = kzalloc(sizeof(*bo), GFP_KERNEL);

	if (!bo)
		return ERR_PTR(-ENOMEM);
	bo->va = atomic64_add_return(ALIGN(size, SZ_2M) + SZ_2M, &next_va) & 0xffe00000;
	return &bo->base.base;
}

static u64 stub_va(struct drm_gem_object *obj)
{
	return container_of(to_drm_gem_shmem_obj(obj), struct stub_bo, base)->va;
}

static const char *stub_fence_name(struct dma_fence *fence)
{
	return "panfrost";
}

static void stub_fence_release(struct dma_fence *fence)
{
	kfree_rcu(container_of(fence, struct stub_job, fence), fence.rcu);
}

static const struct dma_fence_ops stub_fence_ops = {
	.get_driver_name = stub_fence_name,
	.get_timeline_name = stub_fence_name,
	.release = stub_fence_release,
};

static void stub_run(struct work_struct *work)
{
	struct stub_job *job = container_of(work, struct stub_job, work);

	if (job->us)
		usleep_range(job->us, job->us + 20);
	dma_fence_signal(&job->fence);
	dma_fence_put(&job->fence);
}

static int stub_submit(struct drm_device *dev, void *data, struct drm_file *file)
{
	struct drm_panfrost_submit *args = data;
	bool fragment = args->requirements & PANFROST_JD_REQ_FS;
	struct drm_gem_object **bos = NULL;
	struct drm_syncobj *out = NULL;
	struct stub_job *job;
	uint i, shared = 0;
	int ret = 0;

	if (args->bo_handle_count) {
		ret = drm_gem_objects_lookup(file, u64_to_user_ptr(args->bo_handles),
					     args->bo_handle_count, &bos);
		if (ret)
			return ret;
	}
	job = kzalloc(sizeof(*job), GFP_KERNEL);
	if (!job) {
		ret = -ENOMEM;
		goto out;
	}
	INIT_WORK(&job->work, stub_run);
	job->us = fragment ? fragment_us : vertex_us;
	dma_fence_init(&job->fence, &stub_fence_ops, &fence_lock, fence_context,
		       atomic64_inc_return(&seqno));
	/* As panfrost: every buffer of a job carries its fence as a write. */
	for (i = 0; i < args->bo_handle_count; i++) {
		shared += bos[i]->dma_buf != NULL;
		dma_resv_lock(bos[i]->resv, NULL);
		if (!dma_resv_reserve_fences(bos[i]->resv, 1))
			dma_resv_add_fence(bos[i]->resv, &job->fence, DMA_RESV_USAGE_WRITE);
		dma_resv_unlock(bos[i]->resv);
	}
	if (args->out_sync) {
		out = drm_syncobj_find(file, args->out_sync);
		if (out) {
			drm_syncobj_replace_fence(out, &job->fence);
			drm_syncobj_put(out);
		}
	}
	trace_printk("BIRD gpu %s %s shared=%u\n", current->group_leader->comm,
		     fragment ? "fragment" : "vertex", shared);
	queue_work(gpu, &job->work);
out:
	for (i = 0; bos && i < args->bo_handle_count; i++)
		drm_gem_object_put(bos[i]);
	kvfree(bos);
	return ret;
}

static int stub_wait_bo(struct drm_device *dev, void *data, struct drm_file *file)
{
	struct drm_panfrost_wait_bo *args = data;
	struct drm_gem_object *obj = drm_gem_object_lookup(file, args->handle);
	unsigned long timeout = drm_timeout_abs_to_jiffies(args->timeout_ns);
	long ret;

	if (!obj)
		return -ENOENT;
	ret = dma_resv_wait_timeout(obj->resv, DMA_RESV_USAGE_READ, true, timeout);
	if (!ret)
		ret = timeout ? -ETIMEDOUT : -EBUSY;
	drm_gem_object_put(obj);
	return ret;
}

static int stub_create_bo(struct drm_device *dev, void *data, struct drm_file *file)
{
	struct drm_panfrost_create_bo *args = data;
	struct drm_gem_shmem_object *shmem =
		drm_gem_shmem_create(dev, args->flags & PANFROST_BO_HEAP ? SZ_2M : args->size);
	int ret;

	if (IS_ERR(shmem))
		return PTR_ERR(shmem);
	ret = drm_gem_handle_create(file, &shmem->base, &args->handle);
	args->offset = stub_va(&shmem->base);
	drm_gem_object_put(&shmem->base);
	return ret;
}

static int stub_mmap_bo(struct drm_device *dev, void *data, struct drm_file *file)
{
	struct drm_panfrost_mmap_bo *args = data;

	return drm_gem_dumb_map_offset(file, dev, args->handle, &args->offset);
}

static int stub_get_param(struct drm_device *dev, void *data, struct drm_file *file)
{
	struct drm_panfrost_get_param *p = data;

	switch (p->param) {
	case DRM_PANFROST_PARAM_GPU_PROD_ID: p->value = 0x7093; break;
	case DRM_PANFROST_PARAM_SHADER_PRESENT:
	case DRM_PANFROST_PARAM_TILER_PRESENT:
	case DRM_PANFROST_PARAM_L2_PRESENT:
	case DRM_PANFROST_PARAM_NR_CORE_GROUPS:
	case DRM_PANFROST_PARAM_MEM_FEATURES: p->value = 1; break;
	case DRM_PANFROST_PARAM_L2_FEATURES: p->value = 0x07100206; break;
	case DRM_PANFROST_PARAM_TILER_FEATURES: p->value = 0x209; break;
	case DRM_PANFROST_PARAM_MMU_FEATURES: p->value = 0x2821; break;
	case DRM_PANFROST_PARAM_AS_PRESENT: p->value = 0xff; break;
	case DRM_PANFROST_PARAM_JS_PRESENT: p->value = 7; break;
	case DRM_PANFROST_PARAM_MAX_THREADS: p->value = 256; break;
	case DRM_PANFROST_PARAM_TEXTURE_FEATURES0 ...
	     DRM_PANFROST_PARAM_TEXTURE_FEATURES3: p->value = ~0u; break;
	case DRM_PANFROST_PARAM_AFBC_FEATURES: p->value = afbc_features; break;
	case DRM_PANFROST_PARAM_SELECTED_COHERENCY: p->value = DRM_PANFROST_GPU_COHERENCY_NONE; break;
	default: p->value = 0;
	}
	return 0;
}

static int stub_get_bo_offset(struct drm_device *dev, void *data, struct drm_file *file)
{
	struct drm_panfrost_get_bo_offset *args = data;
	struct drm_gem_object *obj = drm_gem_object_lookup(file, args->handle);

	if (!obj)
		return -ENOENT;
	args->offset = stub_va(obj);
	drm_gem_object_put(obj);
	return 0;
}

static int stub_madvise(struct drm_device *dev, void *data, struct drm_file *file)
{
	((struct drm_panfrost_madvise *)data)->retained = 1;
	return 0;
}

#define IOCTL(n, f) DRM_IOCTL_DEF_DRV(PANFROST_##n, f, DRM_RENDER_ALLOW)
static const struct drm_ioctl_desc stub_ioctls[] = {
	IOCTL(SUBMIT, stub_submit), IOCTL(WAIT_BO, stub_wait_bo),
	IOCTL(CREATE_BO, stub_create_bo), IOCTL(MMAP_BO, stub_mmap_bo),
	IOCTL(GET_PARAM, stub_get_param), IOCTL(GET_BO_OFFSET, stub_get_bo_offset),
	IOCTL(MADVISE, stub_madvise),
};

DEFINE_DRM_GEM_FOPS(stub_fops);

/* 1.2: madvise and heaps, before the cached mappings of 1.6 that would need
 * SYNC_BO here. Mesa 24.0.9 knows neither, so its path is the shipped one. */
static const struct drm_driver stub_driver = {
	.driver_features = DRIVER_RENDER | DRIVER_GEM | DRIVER_SYNCOBJ,
	.fops = &stub_fops,
	.ioctls = stub_ioctls,
	.num_ioctls = ARRAY_SIZE(stub_ioctls),
	.gem_create_object = stub_create_object,
	.gem_prime_import_sg_table = drm_gem_shmem_prime_import_sg_table,
	.name = "panfrost",
	.desc = "panfrost stand-in",
	.major = 1,
	.minor = 2,
};

static int __init stub_init(void)
{
	/* Mesa's kmsro looks for the GPU on the platform bus only. */
	struct platform_device *pdev = platform_device_register_simple("gpu", -1, NULL, 0);
	struct drm_device *drm;
	int ret;

	if (IS_ERR(pdev))
		return PTR_ERR(pdev);
	ret = dma_coerce_mask_and_coherent(&pdev->dev, DMA_BIT_MASK(33));
	if (ret)
		return ret;
	gpu = alloc_ordered_workqueue("bird-gpu", WQ_HIGHPRI);
	fence_context = dma_fence_context_alloc(1);
	drm = drm_dev_alloc(&stub_driver, &pdev->dev);
	if (!gpu || IS_ERR(drm))
		return -ENOMEM;
	return drm_dev_register(drm, 0);
}
/* Linked before vkms, as on the H700: the GPU is card0 and the panel card1. */
device_initcall(stub_init);
