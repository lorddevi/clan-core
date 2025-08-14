{
  config,
  lib,
  pkgs,
  ...
}:

let
  clanRollback = pkgs.writeShellApplication {
    name = "clan-rollback";
    runtimeInputs = with pkgs; [
      systemd
      coreutils
    ];
    text = ''
      set -uo pipefail

      # Parse command-line arguments
      TIMER_ID=""
      ROLLBACK_MINUTES=""
      PRE_DEPLOY_GENERATION=""
      ACTION="schedule"  # schedule, cancel, execute, cleanup, or get-generation

      # Auto-generate timer ID from unix timestamp if not provided
      get_system_id() {
        # Use unix timestamp for uniqueness
        TIMESTAMP=$(date -u +%s)
        echo "''${TIMESTAMP}"
      }

      usage() {
        echo "Usage: clan-rollback --action <schedule|cancel|execute|cleanup|get-generation> [OPTIONS]"
        echo ""
        echo "Actions:"
        echo "  schedule       Schedule a rollback timer"
        echo "  cancel         Cancel a rollback timer"
        echo "  execute        Execute rollback immediately"
        echo "  cleanup        Clean up all stale rollback timers and services"
        echo "  get-generation Get current system generation info (returns JSON)"
        echo ""
        echo "Options:"
        echo "  --timer-id ID              Timer identifier (auto-generated if not provided)"
        echo "  --rollback-minutes MIN     Minutes until rollback (for schedule)"
        echo "  --pre-deploy-generation PATH  Path to pre-deployment generation (for schedule/execute)"
        echo ""
        exit 1
      }

      while [[ $# -gt 0 ]]; do
        case $1 in
          --action)
            ACTION="$2"
            shift 2
            ;;
          --timer-id)
            TIMER_ID="$2"
            shift 2
            ;;
          --rollback-minutes)
            ROLLBACK_MINUTES="$2"
            shift 2
            ;;
          --pre-deploy-generation)
            PRE_DEPLOY_GENERATION="$2"
            shift 2
            ;;
          --help|-h)
            usage
            ;;
          *)
            echo "Unknown option: $1"
            usage
            ;;
        esac
      done

      case "$ACTION" in
        schedule)
          # Auto-generate timer ID if not provided
          if [[ -z "''${TIMER_ID}" ]]; then
            TIMER_ID=$(get_system_id)
          fi
          
          ROLLBACK_TIMER_NAME="clan-rollback-''${TIMER_ID}"
          # Output timer name in machine-parseable format (will be hidden from user)
          echo "[TIMER_ID] ''${ROLLBACK_TIMER_NAME}"
          
          # Validate required parameters for scheduling
          if [[ -z "$ROLLBACK_MINUTES" ]]; then
            echo "Error: --rollback-minutes is required for schedule action"
            exit 1
          fi
          
          # Determine rollback script path
          if [[ -n "$PRE_DEPLOY_GENERATION" ]]; then
            ROLLBACK_SCRIPT="$PRE_DEPLOY_GENERATION/bin/switch-to-configuration test"
          else
            ROLLBACK_SCRIPT="/nix/var/nix/profiles/system/bin/switch-to-configuration test"
          fi

          # Create rollback command with logging and self-cleanup
          ROLLBACK_CMD="echo 'Timer ''${TIMER_ID} fired - initiating rollback' && echo 'Target system: ''${PRE_DEPLOY_GENERATION}' && echo 'Running switch-to-configuration test...' && ''${ROLLBACK_SCRIPT} && echo 'Rollback procedure completed' && echo 'Cleaning up rollback timer and service...' && systemctl stop ''${ROLLBACK_TIMER_NAME}.timer 2>/dev/null || true && systemctl stop ''${ROLLBACK_TIMER_NAME}.service 2>/dev/null || true"

          # Schedule the rollback timer (silently)
          if systemd-run \
            --uid=0 \
            --on-active="''${ROLLBACK_MINUTES}min" \
            --unit="''${ROLLBACK_TIMER_NAME}" \
            --description="Clan safe mode rollback timer" \
            --remain-after-exit \
            sh -c "$ROLLBACK_CMD" >/dev/null 2>&1; then
            :  # Success - no output needed, timer ID already printed
          else
            echo "Failed to schedule rollback timer. Proceeding with caution."
            exit 1
          fi
          ;;
          
        cancel)
          # Cancel a rollback timer  
          if [[ -z "''${TIMER_ID}" ]]; then
            echo "Error: --timer-id is required for cancel action (must match the ID used when scheduling)"
            exit 1
          fi
          
          ROLLBACK_TIMER_NAME="clan-rollback-''${TIMER_ID}"
          echo "Cancelling rollback timer: ''${ROLLBACK_TIMER_NAME}"
          
          systemctl stop "''${ROLLBACK_TIMER_NAME}.timer" 2>/dev/null || true
          systemctl stop "''${ROLLBACK_TIMER_NAME}.service" 2>/dev/null || true
          ;;
          
        execute)
          # Execute rollback immediately
          if [[ -n "$PRE_DEPLOY_GENERATION" ]]; then
            ROLLBACK_SCRIPT="$PRE_DEPLOY_GENERATION/bin/switch-to-configuration test"
          else
            ROLLBACK_SCRIPT="/nix/var/nix/profiles/system/bin/switch-to-configuration test"
          fi
          
          echo "Executing immediate rollback..."
          echo "Target system: $PRE_DEPLOY_GENERATION"
          
          if $ROLLBACK_SCRIPT; then
            echo "System rolled back successfully"
          else
            echo "Rollback failed with error"
            exit 1
          fi
          ;;
          
        cleanup)
          # Clean up any stale rollback timers and services from previous deployments
          echo "Cleaning up stale rollback timers and services..."
          
          # List all clan-rollback-* units and stop them
          STALE_UNITS=$(systemctl list-units 'clan-rollback-*' --no-legend --no-pager | awk '{print $1}')
          
          if [[ -n "$STALE_UNITS" ]]; then
            echo "$STALE_UNITS" | while read -r unit; do
              echo "Stopping $unit"
              systemctl stop "$unit" 2>/dev/null || true
            done
            echo "Cleanup completed"
          else
            echo "No stale rollback timers found"
          fi
          ;;
          
        get-generation)
          # Get current system generation information
          # Returns JSON format for easy parsing
          
          # Get generation number from profile link
          GEN_NUM=""
          PROFILE_LINK=$(readlink /nix/var/nix/profiles/system 2>/dev/null || true)
          if [[ -n "$PROFILE_LINK" ]]; then
            # Extract generation number from system-123-link format
            if [[ "$PROFILE_LINK" =~ system-([0-9]+)-link ]]; then
              GEN_NUM="''${BASH_REMATCH[1]}"
            fi
          fi
          
          # Get current system path
          GEN_PATH=$(readlink -f /run/current-system 2>/dev/null || echo "")
          
          # Output in JSON format for easy parsing
          echo "{\"number\": \"$GEN_NUM\", \"path\": \"$GEN_PATH\"}"
          ;;
          
        *)
          echo "Error: Invalid action: $ACTION"
          usage
          ;;
      esac
    '';
  };
in
{
  options.clan.core.rollback = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = ''
        Enable the clan rollback script in the system closure.
        This allows safe deployment with automatic rollback capabilities.
      '';
    };
  };

  config = lib.mkIf config.clan.core.rollback.enable {
    environment.systemPackages = [ clanRollback ];
  };
}
