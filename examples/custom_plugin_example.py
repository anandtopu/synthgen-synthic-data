"""Example custom generator plugin.

Run with:
    synthgen generate -c my_cfg.yaml --plugin examples.custom_plugin_example
"""

from synthetic_data.generators import Generator, GenerationContext, register


@register("zipcode_us")
class ZipcodeUS(Generator):
    """US zipcode in `12345` or `12345-6789` form."""

    def setup(self) -> None:
        self.with_plus_four = bool(self._optional("with_plus_four", False))

    def generate(self, ctx: GenerationContext) -> str:
        base = f"{ctx.rng.randint(10000, 99999):05d}"
        if self.with_plus_four:
            return f"{base}-{ctx.rng.randint(1000, 9999):04d}"
        return base


@register("ssn_masked")
class MaskedSSN(Generator):
    """`***-**-1234` style masked SSN safe for non-prod environments."""

    def generate(self, ctx: GenerationContext) -> str:
        return f"***-**-{ctx.rng.randint(1000, 9999):04d}"
