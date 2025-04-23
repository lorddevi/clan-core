{ config, lib, ... }:
{
  config = lib.mkIf (config.clan.core.facts.publicStore == "vm") {
    clan.core.facts.publicModule = "clan_lib.facts.public_modules.vm";
  };
}
