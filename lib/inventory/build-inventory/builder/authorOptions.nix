{ lib, ... }:
{
  options.perInstance = lib.mkOption {
    default = { };
    type = lib.types.deferredModule;
  };
  # One global import per service
  options.perService = lib.mkOption {
    type = lib.types.submoduleWith {
      modules = [
        {
          options = {
            nixosModule = lib.mkOption {
              type = lib.types.deferredModule;
              default = { };
            };
          };
        }
      ];
    };
    default = { };
  };
  options.interface = lib.mkOption {
    default = { };
    type = lib.types.deferredModule;
  };
}
