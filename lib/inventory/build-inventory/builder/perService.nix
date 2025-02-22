{ lib, config, ...}: {
  options.debug = lib.traceVal (lib.mkOption {
    type = lib.types.raw;
    default = config.serviceName;
  });
}
