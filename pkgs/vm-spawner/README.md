## VM Spawner

This tool is for enabling a better manual debugging process.
We have two commands:

`cvm` -> Which creates a VM on a cloud company, right now only Hetzner is supported
`kvm` -> Which uses libvirt and ssh to spawn self hosted VMs


## cvm Examples

Create a VM on Hetzner:

```bash
cvm c -m "milo|x86_64"
```

Destroy all `cvm` created machines:
```bash
cvm d
```

### Assumptions
- Assumes you have a Hetzner account and asks you for the API token.
- API token is set in TF_VAR_hcloud_token env var


