# ADR-04: Defining Hardware Capabilities/Requirements for Clan Modules

**Status:** Proposed

## Context

Clan and Nix Modules often have implicit or explicit hardware dependencies. For example, an AI inference module might require an NVIDIA GPU with a specific compute capability, or a high-performance computing module might need a certain number of CPU cores and RAM.

Currently, these constraints are often undocumented or enforced via Nix warnings/assertions evaluated *during* deployment (e.g., based on a hardware fact report like `nixosFacter`). This approach has several drawbacks:

1.  **Late Feedback:** Users only discover incompatibilities after attempting deployment, leading to frustration and wasted time.
2.  **Poor User Experience:** Nix build/evaluation errors can be cryptic and difficult for end-users to parse.
3.  **Lack of Pre-flight Checks:** It's hard for UIs or planning tools to determine if a desired configuration is feasible on specific hardware *before* initiating deployment.
4.  **Inflexibility:** Simple tags (e.g., `gpu_required = true;`) are often insufficient for expressing complex requirements (e.g., "NVIDIA GPU generation 5+ *or* AMD GPU ROCm compatible").

We need a structured, machine-readable way for modules to declare their hardware requirements, enabling early validation and integration with user-facing tools.

## Decision Drivers

*   **Early Validation:** Provide feedback on hardware compatibility *before* deployment attempts.
*   **UI Integration:** Enable UIs to visualize aggregated hardware requirements as users compose their desired system ("dream machine").
*   **Expressiveness:** Allow modules to define complex and specific hardware constraints beyond simple flags.
*   **Clarity:** Clearly communicate hardware needs to users in both human-readable and machine-checkable formats.
*   **Composability:** Requirements from multiple selected modules should be aggregatable.

## Considered Options

1.  **Status Quo (Late Nix Assertions):** Continue using Nix warnings/assertions based on `nixosFacter` during deployment.
    *   Pros: No changes needed to module definition structure (initially).
    *   Cons: Fails to meet key drivers (Early Validation, UI Integration, Clarity).
2.  **Simple Predefined Flags/Tags:** Introduce a fixed set of boolean flags (e.g., `requires_nvidia`, `requires_high_ram`) within modules.
    *   Pros: Simple to implement and understand initially.
    *   Cons: Not expressive enough for complex/specific requirements (GPU models/versions, CPU features, RAM amounts, specific peripherals). Becomes unwieldy as more flags are added.
3.  **Structured Capability Definition within Modules:** Define a dedicated structure within modules to declare requirements, including check logic and descriptions.
    *   Pros: Meets all decision drivers (Expressive, Early Validation possible, UI-friendly, Clear).
    *   Cons: Requires defining a new structure and updating modules. Relies on the availability and structure of hardware information (like `nixosFacter`).

## Decision

We will adopt **Option 3: Structured Capability Definition within Modules**. This provides the necessary expressiveness and structure to enable early validation and UI integration, directly addressing the shortcomings of the current approach.

## Proposed Change

We introduce a new attribute set named `hardwareRequirements` (or potentially `capabilities` if that term is strongly preferred, though `hardwareRequirements` might be clearer) within a module's `roles.<roleName>` definition.

1.  **Structure:** The `hardwareRequirements` attrset maps a human-readable **Requirement Name** (string) to an attribute set containing:
    *   `check`: A Nix function that accepts the hardware fact report (e.g., `nixosFacter`) as input and returns `true` if the requirement is met by the hardware, `false` otherwise.
    *   `description`: A human-readable string describing the requirement in detail (e.g., "Requires an NVIDIA GPU (Pascal architecture or newer) with at least 8GB VRAM").

2.  **Example:**

```nix
{ lib, ... }: {
  # Example Clan Module Definition
  roles.ai-inference-server = {
    description = "Runs AI models on GPU";

    hardwareRequirements = {
      # Key: Human-readable requirement name
      "NVIDIA GPU (Pascal+, 8GB+ VRAM)" = {
        # Value: Attrset with check logic and description

        # Function to check against hardware facts
        check = { nixosFacter, ... }: # Assuming nixosFacter contains structured hardware info
          let
            gpus = nixosFacter.gpus or []; # Example path to GPU info
            isPascalOrNewer = gpu: gpu.isNvidia && (gpu.architectureVersion or 0) >= 6; # Example check logic
            hasEnoughVram = gpu: (gpu.vramGB or 0) >= 8;
          in
            builtins.any (gpu: isPascalOrNewer gpu && hasEnoughVram gpu) gpus;

        # Human-readable explanation for UI/docs
        description = "Requires an NVIDIA GPU (Pascal architecture or newer) with at least 8GB VRAM for model processing.";
      };

      "Sufficient CPU Cores" = {
        check = { nixosFacter, ... }: (nixosFacter.cpu.cores or 0) >= 4;
        description = "Requires at least 4 CPU cores for efficient data handling.";
      };

      # Add more requirements as needed...
      # "Minimum RAM" = { ... };
      # "AVX2 Support" = { ... };
    };

    # ... other role configurations (NixOS options, etc.)
  };

  # ... other parts of the module
}