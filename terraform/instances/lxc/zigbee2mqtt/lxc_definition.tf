locals {
  lxc_definitions = [
    {
      name         = "ct-zigbee2mqtt"
      hostname     = "ct-zigbee2mqtt"
      target_node  = var.zigbee2mqtt_target_node
      vmid         = 404
      ansible_user = "root"

      template_file_id = var.zigbee2mqtt_template_file_id
      os_type          = "debian"

      unprivileged  = true
      start_on_boot = true
      started       = true
      tags = [
        "automation",
        "zigbee2mqtt",
      ]

      ssh_bootstrap = {
        enabled         = true
        package_manager = "apt-get"
        packages        = ["openssh-server"]
        services        = ["ssh"]
        wait_for_ssh    = true
      }

      cpu_cores      = 2
      memory_mb      = 1024
      swap_mb        = 1024
      rootfs_size_gb = 4

      ip_address    = "192.168.20.4"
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
        mknod   = true
      }
    }
  ]
}
