#!/usr/bin/env bash
set -euo pipefail

# git and bash are intentionally omitted because this script assumes they exist.
readonly REQUIRED_TOOLS=(
  pre-commit
  python3
  rg
  sops
  terraform
  packer
  ansible-lint
  kubectl
  helm
  flux
  ansible-playbook
  op
  jq
  yq
  kubeconform
  trivy
  checkov
  shellcheck
  shfmt
)

readonly REQUIRED_COLLECTIONS=(
  ansible.posix
  community.general
)

readonly ARCH_DISTRO_TOKENS=(
  arch
  archlinux
)

readonly UBUNTU_DISTRO_TOKENS=(
  ubuntu
)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly SCRIPT_DIR

REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
readonly REPO_ROOT

MODE="check"
DETECTED_DISTRO_ID=""
DETECTED_DISTRO_LIKE=""
DISTRO_FAMILY=""
PRESENT_TOOLS=()
MISSING_TOOLS=()
PACMAN_PACKAGES_TO_INSTALL=()
APT_PACKAGES_TO_INSTALL=()
BREW_PACKAGES_TO_INSTALL=()
SNAP_CLASSIC_PACKAGES_TO_INSTALL=()
MANUAL_TOOLS_TO_INSTALL=()

usage() {
  cat << 'EOF'
Usage: scripts/bootstrap-host-tools.sh [--check | --install]

Checks whether required host tools are available for this repository.

Modes:
  --check    Check tools and print placeholders for missing installs (default)
  --install  Install only missing tools via the distro package manager

Notes:
  - Supported distributions: Arch-based and Ubuntu.
  - git and bash are assumed to already be installed.
  - Missing package-manager-backed packages are installed in one command when possible.
  - Ubuntu may use apt, Homebrew, and snap before falling back to manual steps.
  - --install also installs the required Ansible collections via ansible-galaxy,
    using ansible/ansible.cfg so configured collection paths apply.
EOF
}

log_info() {
  printf 'INFO: %s\n' "$*"
}

log_warn() {
  printf 'WARN: %s\n' "$*" >&2
}

die() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

command_exists() {
  command -v "$1" > /dev/null 2>&1
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --check)
        MODE="check"
        ;;
      --install)
        MODE="install"
        ;;
      -h | --help)
        usage
        exit 0
        ;;
      *)
        die "Unknown argument: $1"
        ;;
    esac
    shift
  done
}

detect_distro() {
  local os_release_path="/etc/os-release"

  [[ -r "$os_release_path" ]] || die "Cannot read $os_release_path"

  # shellcheck disable=SC1090
  . "$os_release_path"

  [[ -n "${ID:-}" ]] || die "Could not determine distro ID from $os_release_path"

  DETECTED_DISTRO_ID="$ID"
  DETECTED_DISTRO_LIKE="${ID_LIKE:-}"
}

ensure_supported_distro() {
  local token

  detect_distro

  for token in "${ARCH_DISTRO_TOKENS[@]}"; do
    if [[ "$DETECTED_DISTRO_ID" == "$token" || " $DETECTED_DISTRO_LIKE " == *" $token "* ]]; then
      DISTRO_FAMILY="arch"
      return
    fi
  done

  for token in "${UBUNTU_DISTRO_TOKENS[@]}"; do
    if [[ "$DETECTED_DISTRO_ID" == "$token" || " $DETECTED_DISTRO_LIKE " == *" $token "* ]]; then
      DISTRO_FAMILY="ubuntu"
      return
    fi
  done

  die "Unsupported distro '$DETECTED_DISTRO_ID'. Supported distros are Arch-based and Ubuntu."
}

check_required_tools() {
  local tool

  PRESENT_TOOLS=()
  MISSING_TOOLS=()

  for tool in "${REQUIRED_TOOLS[@]}"; do
    if command_exists "$tool"; then
      PRESENT_TOOLS+=("$tool")
    else
      MISSING_TOOLS+=("$tool")
    fi
  done
}

prepare_arch_package_plan() {
  local tool="$1"

  case "$tool" in
    pre-commit | sops | terraform | packer | ansible-lint | kubectl | helm | jq | yq | kubeconform | trivy | shellcheck | shfmt)
      PACMAN_PACKAGES_TO_INSTALL+=("$tool")
      ;;
    python3) PACMAN_PACKAGES_TO_INSTALL+=(python python-pip) ;;
    rg) PACMAN_PACKAGES_TO_INSTALL+=(ripgrep) ;;
    ansible-playbook) PACMAN_PACKAGES_TO_INSTALL+=(ansible) ;;
    flux) PACMAN_PACKAGES_TO_INSTALL+=(fluxcd) ;;
    op) PACMAN_PACKAGES_TO_INSTALL+=(1password-cli) ;;
    checkov) PACMAN_PACKAGES_TO_INSTALL+=(python-pipx) ;;
    *) die "No package mapping defined for tool: $tool" ;;
  esac
}

prepare_ubuntu_package_plan() {
  local tool="$1"

  case "$tool" in
    pre-commit | python3 | ansible-lint | jq | yq | shellcheck)
      APT_PACKAGES_TO_INSTALL+=("$tool")
      ;;
    rg) APT_PACKAGES_TO_INSTALL+=(ripgrep) ;;
    ansible-playbook) APT_PACKAGES_TO_INSTALL+=(ansible) ;;
    kubeconform | trivy | checkov | shfmt | sops | helm)
      BREW_PACKAGES_TO_INSTALL+=("$tool")
      ;;
    kubectl) BREW_PACKAGES_TO_INSTALL+=(kubernetes-cli) ;;
    flux) BREW_PACKAGES_TO_INSTALL+=(fluxcd/tap/flux) ;;
    terraform) SNAP_CLASSIC_PACKAGES_TO_INSTALL+=(terraform) ;;
    packer | op) MANUAL_TOOLS_TO_INSTALL+=("$tool") ;;
    *) die "No Ubuntu package mapping defined for tool: $tool" ;;
  esac
}

build_install_plan() {
  local tool

  PACMAN_PACKAGES_TO_INSTALL=()
  APT_PACKAGES_TO_INSTALL=()
  BREW_PACKAGES_TO_INSTALL=()
  SNAP_CLASSIC_PACKAGES_TO_INSTALL=()
  MANUAL_TOOLS_TO_INSTALL=()

  for tool in "${MISSING_TOOLS[@]}"; do
    case "$DISTRO_FAMILY" in
      arch) prepare_arch_package_plan "$tool" ;;
      ubuntu) prepare_ubuntu_package_plan "$tool" ;;
      *) die "Unsupported distro family '$DISTRO_FAMILY'" ;;
    esac
  done
}

print_manual_install_hint() {
  local tool="$1"

  case "$tool" in
    packer)
      printf '    - packer: install manually from the HashiCorp package repository or release artifact.\n' >&2
      ;;
    op)
      printf '    - op: install the 1Password CLI from https://www.1password.dev/cli/get-started/ and place it on PATH.\n' >&2
      ;;
  esac
}

print_tool_report() {
  local tool

  log_info "Present tools (${#PRESENT_TOOLS[@]}):"
  for tool in "${PRESENT_TOOLS[@]}"; do
    printf '  - %s\n' "$tool"
  done

  if [[ ${#MISSING_TOOLS[@]} -eq 0 ]]; then
    return
  fi

  log_warn "Missing or unavailable required tools (${#MISSING_TOOLS[@]}):"
  for tool in "${MISSING_TOOLS[@]}"; do
    printf '  - %s\n' "$tool" >&2
  done
}

print_package_command() {
  local manager="$1" command="$2"
  shift 2

  if (($# == 0)); then
    printf '  No %s packages need installation.\n' "$manager" >&2
    return
  fi

  printf '  %s' "$command" >&2
  printf ' %q' "$@" >&2
  printf '\n' >&2
}

print_install_plan() {
  local tool

  cat >&2 << EOF
Detected distro: $DETECTED_DISTRO_ID
Install plan for missing tools:
EOF

  case "$DISTRO_FAMILY" in
    arch)
      print_package_command pacman 'sudo pacman -S --needed' "${PACMAN_PACKAGES_TO_INSTALL[@]}"
      printf '  No AUR packages need installation.\n' >&2
      printf '  No manual installs are required.\n' >&2
      ;;
    ubuntu)
      print_package_command apt 'sudo apt-get update && sudo apt-get install -y' "${APT_PACKAGES_TO_INSTALL[@]}"
      print_package_command Homebrew 'brew install' "${BREW_PACKAGES_TO_INSTALL[@]}"
      print_package_command snap 'sudo snap install --classic' "${SNAP_CLASSIC_PACKAGES_TO_INSTALL[@]}"

      if [[ ${#MANUAL_TOOLS_TO_INSTALL[@]} -gt 0 ]]; then
        printf '  Manual installation still required for:\n' >&2
        for tool in "${MANUAL_TOOLS_TO_INSTALL[@]}"; do
          print_manual_install_hint "$tool"
        done
      else
        printf '  No manual Ubuntu installs are required.\n' >&2
      fi
      ;;
    *)
      die "Unsupported distro family '$DISTRO_FAMILY'"
      ;;
  esac
}

install_missing_tools() {
  case "$DISTRO_FAMILY" in
    arch)
      if [[ ${#PACMAN_PACKAGES_TO_INSTALL[@]} -gt 0 ]]; then
        log_info "Installing missing pacman packages"
        sudo pacman -S --needed "${PACMAN_PACKAGES_TO_INSTALL[@]}"
      fi

      if [[ " ${MISSING_TOOLS[*]} " == *" checkov " ]]; then
        export PATH="$HOME/.local/bin:$PATH"
        if ! command_exists checkov; then
          log_info "Installing Checkov with pipx"
          pipx install checkov
        fi
      fi
      ;;
    ubuntu)
      if [[ ${#APT_PACKAGES_TO_INSTALL[@]} -gt 0 ]]; then
        log_info "Installing missing apt packages"
        sudo apt-get update
        sudo apt-get install -y "${APT_PACKAGES_TO_INSTALL[@]}"
      fi

      if [[ ${#BREW_PACKAGES_TO_INSTALL[@]} -gt 0 ]]; then
        command_exists brew || die "Homebrew is required to install some Ubuntu tools. Install brew and rerun the script."
        log_info "Installing missing Homebrew packages"
        brew install "${BREW_PACKAGES_TO_INSTALL[@]}"
      fi

      if [[ ${#SNAP_CLASSIC_PACKAGES_TO_INSTALL[@]} -gt 0 ]]; then
        command_exists snap || die "snap is required to install some Ubuntu tools. Install snapd and rerun the script."
        log_info "Installing missing snap packages"
        sudo snap install --classic "${SNAP_CLASSIC_PACKAGES_TO_INSTALL[@]}"
      fi

      if [[ ${#MANUAL_TOOLS_TO_INSTALL[@]} -gt 0 ]]; then
        print_install_plan
        die "Some required tools still need manual installation on Ubuntu. Install them and rerun the script."
      fi
      ;;
    *)
      die "Unsupported distro family '$DISTRO_FAMILY'"
      ;;
  esac
}

install_ansible_collections() {
  command_exists ansible-galaxy || die "ansible-galaxy is required to install Ansible collections."

  log_info "Installing required Ansible collections: ${REQUIRED_COLLECTIONS[*]}"
  (
    cd "$REPO_ROOT"
    ANSIBLE_CONFIG="$REPO_ROOT/ansible/ansible.cfg" ansible-galaxy collection install "${REQUIRED_COLLECTIONS[@]}"
  )
}

initialize_pre_commit_hooks() {
  log_info "Initializing pre-commit hooks from repo root"
  (
    cd "$REPO_ROOT"
    pre-commit install
  )
}

main() {
  parse_args "$@"
  ensure_supported_distro
  check_required_tools
  print_tool_report

  if [[ ${#MISSING_TOOLS[@]} -eq 0 ]]; then
    if [[ "$MODE" == "install" ]]; then
      install_ansible_collections
      initialize_pre_commit_hooks
    fi

    log_info "All required host tools are already installed."
    exit 0
  fi

  build_install_plan

  if [[ "$MODE" == "install" ]]; then
    install_missing_tools
    check_required_tools
    print_tool_report

    if [[ ${#MISSING_TOOLS[@]} -eq 0 ]]; then
      install_ansible_collections
      initialize_pre_commit_hooks
      log_info "All required host tools are now installed."
      exit 0
    fi

    die "Some required tools are still missing after installation."
  fi

  print_install_plan
  exit 1
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi
