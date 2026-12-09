from django.db import models


class LowercaseMixin:
    """
    Store only lower case values
    """

    def to_python(self, value):
        value = super().to_python(value)
        if isinstance(value, str):
            return value.lower()
        return value

    def pre_save(self, model_instance, add):
        # Keep the instance in step with what we're about to store
        value = self.to_python(super().pre_save(model_instance, add))
        setattr(model_instance, self.attname, value)
        return value


class LowercaseCharField(LowercaseMixin, models.CharField):
    pass


class LowercaseSlugField(LowercaseMixin, models.SlugField):
    pass


class LowercaseTextField(LowercaseMixin, models.TextField):
    pass
