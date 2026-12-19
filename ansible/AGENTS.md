# Ansible Agent Notes

Read the root `AGENTS.md` first. Ansible configures Terraform-provisioned infrastructure and independently managed hosts and clusters.

## Ownership
- Keep playbooks thin. Compose roles and put logic in the owning role's defaults, vars, handlers, and tasks. Never bypass an existing role with ad hoc playbook logic.
- Fix Terraform-owned topology in Terraform. Never hand-edit generated inventory such as `ansible/inventories/k3s-nodes.yml`.
- After Terraform inventory or topology changes, verify host groups, labels, hostnames, users, and role assumptions before diagnosing Ansible failures or changing playbooks.
- Outside `ansible/`, explicitly preserve `ansible.cfg` for role paths, inventory defaults, and command behavior.

## Validation
```bash
ANSIBLE_CONFIG=ansible/ansible.cfg ansible-lint ansible/playbooks/ ansible/roles/
ANSIBLE_CONFIG=ansible/ansible.cfg ansible-playbook ansible/playbooks/k3s_cluster.yml --syntax-check
# With reachable target hosts:
ANSIBLE_CONFIG=ansible/ansible.cfg ansible-playbook ansible/playbooks/k3s_cluster.yml --check
```

Substitute each modified playbook for `k3s_cluster.yml`. Run `--check` when possible with approved access to reachable hosts.
