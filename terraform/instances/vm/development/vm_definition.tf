data "external" "domain_power" {
  program = ["bash", "-ec", <<-SCRIPT
    name=$(jq -er .name)
    active_domains=$(ssh -o BatchMode=yes -o ConnectTimeout=5 unraid 'virsh -c qemu:///system list --name')
    running=false
    if grep -Fxq -- "$name" <<< "$active_domains"; then
      running=true
    fi
    printf '{"running":"%s"}\n' "$running"
  SCRIPT
  ]

  query = { name = local.vm_name }
}

locals {
  vm_name = "development"

  vm_definition = [{
    name               = local.vm_name
    ansible_user       = "dev"
    ip_address         = "192.168.10.101"
    vm_cores           = 12
    vm_memory_mb       = 24576
    disk_path          = "/mnt/apps/domains/development/vdisk1.qcow2"
    cloudinit_path     = "/mnt/apps/domains/development/cloudinit.iso"
    os_type            = "ubuntu"
    running            = tobool(data.external.domain_power.result.running)
    start_at_node_boot = true
  }]
}
