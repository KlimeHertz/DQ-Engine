from typing import Union

from yaml import SafeLoader, load

from source.cli.context import context
from source.helpers.errors import errors, ErrorSeverity

errors.register("E033", "Failed to load config file", ErrorSeverity.ERROR)

class config_manager:
    def __init__(self, ctx: context):
        self._config = {}
        self._ctx = ctx

    def loadRulesConfig(self) -> Union[list, errors]:
        """
        Loads the .yaml config file from the input location contained in the context object and returns the rules object.
        @return: list of rules or errors object in case of failure
        """
        try:
            with open(self._ctx.rulesConfig, "r") as f:
                config = load(f, Loader=SafeLoader) or {}
                self._config = config
                
            rules = config.get("rules", [])            
            return rules
        
        except Exception as e:
            return errors("E033", str(e))
