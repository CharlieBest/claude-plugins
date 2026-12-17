---
name: proxmox
description: Proxmox VE how-to - create VMs and LXC containers from the CLI, build cloud-init VM templates, pass through disks and GPUs, storage, networking (bridges, VLANs) and safe upgrades. Use for anything Proxmox, PVE, qm, pct, vzdump, cloud-init template, or choosing VM vs LXC.
---

# Proxmox VE

Run commands on the Proxmox host as root. **Confirm the VMID, storage and bridge names with the user** first (`qm list`, `pct list`, `pvesm status`, `ip -br a`). Don't assume `local-lvm` or `vmbr0`.

## VM or LXC?
- **LXC:** Linux services such as Docker hosts, Pi-hole, Jellyfin with iGPU or web apps. It's light and shares the host kernel. Use **unprivileged** containers. Docker inside an LXC needs `--features nesting=1,keyctl=1`.
- **VM:** anything that needs its own kernel, such as Windows, other OSes, untrusted workloads, PCIe passthrough, or Kubernetes nodes. Also use a VM when you want the strongest isolation.

## LXC from a template
```bash
pveam update && pveam available --section system | grep -E 'debian|ubuntu'   # pick a current template
pveam download local <template-file>
pct create 110 local:vztmpl/<template-file> \
  --hostname docker01 --unprivileged 1 --features nesting=1,keyctl=1 \
  --cores 2 --memory 4096 --swap 512 --rootfs <storage>:16 \
  --net0 name=eth0,bridge=vmbr0,ip=dhcp --ssh-public-keys ~/.ssh/id_ed25519.pub --onboot 1
pct start 110 && pct enter 110
```

## Cloud-init VM template (build once, clone forever)
```bash
# download a current cloud image (e.g. Debian genericcloud or Ubuntu server cloudimg .img/.qcow2)
qm create 9000 --name debian-cloud --memory 2048 --cores 2 --cpu host \
  --net0 virtio,bridge=vmbr0 --scsihw virtio-scsi-single --agent enabled=1 --ostype l26
qm set 9000 --scsi0 <storage>:0,import-from=/root/<cloud-image>,discard=on,ssd=1
qm set 9000 --ide2 <storage>:cloudinit --boot order=scsi0 --serial0 socket --vga serial0
qm set 9000 --ciuser admin --sshkeys ~/.ssh/id_ed25519.pub --ipconfig0 ip=dhcp
qm template 9000
# new VM:
qm clone 9000 120 --name app01 --full && qm resize 120 scsi0 +30G && qm set 120 --ipconfig0 ip=192.168.1.120/24,gw=192.168.1.1 && qm start 120
```
Install `qemu-guest-agent` in the guest so shutdowns and backups are clean.

## Networking
- VLAN-aware bridge: in `/etc/network/interfaces`, set `bridge-vlan-aware yes` on `vmbr0`, then give the guest `--net0 virtio,bridge=vmbr0,tag=20`.
- Put admin interfaces (Proxmox UI on 8006, NAS, switches) on a management VLAN, and reach them remotely over Tailscale. **Never port-forward 8006.**

## Passthrough
- Disk: `qm set 120 --scsi1 /dev/disk/by-id/<id>` (always by-id, never `/dev/sdX`).
- GPU/PCIe: enable IOMMU (`intel_iommu=on` or AMD default) in the kernel command line, then load the vfio modules, then `qm set 120 --hostpci0 0000:01:00,pcie=1` (machine type q35). iGPU for LXC transcoding: pass `/dev/dri` through with `dev0: /dev/dri/renderD128,gid=<render gid>`.

## Safe upgrades
1. Back up first (`vzdump` or PBS), and check `pveversion -v`.
2. `apt update && apt full-upgrade`. Never `apt upgrade` alone on PVE.
3. Major versions: follow the official upgrade guide and run its checker script (`pveXtoY --full`) before changing repos.
4. Use the no-subscription repo if there's no subscription, and remove the enterprise repo to avoid 401 errors.

## Don't
- Don't run Docker directly on the Proxmox host. Put it in a VM or LXC.
- Don't use ZFS on hardware RAID, or SMR drives for ZFS.
- Don't overcommit memory with ZFS without setting the ARC limit (`zfs_arc_max`).
