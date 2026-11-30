from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

UNITS = (
    "g",
    "kg",
    "ml",
    "l",
    "tsp",
    "tbsp",
    "cup",
    "oz",
    "lb",
    "fl_oz",
    "piece",
    "clove",
    "pinch",
    "can",
    "bunch",
    "to_taste",
)
US_UNITS = {"cup", "oz", "lb", "fl_oz"}
EU14 = (
    "gluten",
    "crustaceans",
    "eggs",
    "fish",
    "peanuts",
    "soybeans",
    "milk",
    "tree_nuts",
    "celery",
    "mustard",
    "sesame",
    "sulphites",
    "lupin",
    "molluscs",
)
SOURCE_TYPES = ("themealdb", "team", "book", "web")

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Minutes = Annotated[int, Field(ge=0)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Source(Strict):
    type: Literal[SOURCE_TYPES]
    url: str | None
    note: str | None


class Time(Strict):
    prep_min: Minutes
    cook_min: Minutes
    total_min: Minutes


class Diet(Strict):
    vegetarian: bool
    vegan: bool
    gluten_free: bool
    dairy_free: bool
    nut_free: bool


class Ingredient(Strict):
    qty: Annotated[float, Field(gt=0)] | None
    unit: Literal[UNITS]
    item: Text
    prep: str | None

    @model_validator(mode="after")
    def qty_only_missing_for_to_taste(self):
        if self.qty is None and self.unit != "to_taste":
            raise ValueError(f"qty is null but unit is '{self.unit}'; only 'to_taste' may have no quantity")
        return self


class Substitution(Strict):
    for_: Text = Field(alias="for")
    use: Text
    why: Text


class Recipe(Strict):
    id: Annotated[str, StringConstraints(pattern=r"^r\d{3}$")]
    title: Text
    source: Source
    curated_by: Text
    checked_by: str | None
    cuisine: Text
    course: Text
    servings: Annotated[int, Field(gt=0)]
    time: Time
    diet: Diet
    allergens: list[Literal[EU14]]
    ingredients: Annotated[list[Ingredient], Field(min_length=1)]
    steps: Annotated[list[Text], Field(min_length=1)]
    equipment: list[Text]
    tips: list[Text]
    substitutions: list[Substitution]

    @field_validator("allergens")
    @classmethod
    def no_repeated_allergens(cls, value):
        repeated = sorted({a for a in value if value.count(a) > 1})
        if repeated:
            raise ValueError(f"listed more than once: {', '.join(repeated)}")
        return value
