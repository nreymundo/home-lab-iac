locals {
  lxc_definitions = [
    {
      name         = "ct-emqx"
      hostname     = "ct-emqx"
      target_node  = var.emqx_target_node
      vmid         = 403
      ansible_user = "root"

      template_file_id = var.emqx_template_file_id
      os_type          = "debian"

      unprivileged  = true
      start_on_boot = true
      started       = true
      tags = [
        "mqtt",
        "automation",
      ]

      ssh_bootstrap = {
        enabled         = true
        package_manager = "apt-get"
        packages        = ["openssh-server"]
        services        = ["ssh"]
        wait_for_ssh    = true
      }

      cpu_cores      = 1
      memory_mb      = 512
      swap_mb        = 512
      rootfs_size_gb = 10

      ip_address    = "192.168.20.3"
      ip_prefix_len = 24
      gateway_ip    = "192.168.20.1"
      dns_servers = [
        "192.168.10.1",
      ]
      network = {
        vlan_id = 20
      }

      features = {
        nesting = true
        keyctl  = true
      }
    }
  ]
}
