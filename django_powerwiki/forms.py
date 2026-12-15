from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.forms import inlineformset_factory
from django_fancy_formset import FancyInlineFormSet

from . import app_settings
from .models import ApiKey, Asset, Page, Wiki, WikiApiPermission, WikiUserPermission


class PageForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Inherit markup engine from parent
        if not self.instance.pk and self.initial.get("wiki"):
            self.initial["markup_engine"] = self.initial["wiki"].markup_engine

    class Meta:
        model = Page
        fields = ["wiki", "path", "title", "markup_engine", "content"]
        widgets = {
            "wiki": forms.HiddenInput(),
            "path": forms.HiddenInput(),
            "title": forms.TextInput(
                attrs={"placeholder": "Title", "autocomplete": "off"}
            ),
            "content": forms.Textarea(),
        }


class AssetForm(forms.ModelForm):
    class Meta:
        model = Asset
        fields = ["wiki", "name", "file"]
        widgets = {
            "wiki": forms.HiddenInput(),
            "name": forms.HiddenInput(),
        }


class WikiChoiceIterator(forms.models.ModelChoiceIterator):
    """
    Iterate over wikis as a tree
    """

    def __iter__(self):
        if self.field.empty_label is not None:
            yield ("", self.field.empty_label)
        for wiki in self.queryset.tree():
            yield self.choice(wiki)


class WikiChoiceField(forms.ModelChoiceField):
    """
    Choose a wiki from a tree, with nested wikis indented below their parents
    """

    iterator = WikiChoiceIterator

    def label_from_instance(self, obj):
        # Can't reliably indent select with CSS, set indent as part of the label
        return "\u2003" * getattr(obj, "tree_depth", 0) + obj.title


class WikiMultipleChoiceField(forms.ModelMultipleChoiceField):
    """
    Choose wikis from a tree - see WikiCheckboxSelectMultiple for how it is shown
    """

    iterator = WikiChoiceIterator


class WikiCheckboxSelectMultiple(forms.CheckboxSelectMultiple):
    """
    Checkboxes for wikis
    """

    template_name = "powerwiki/widgets/wiki_checkbox_select.html"

    def get_context(self, name, value, attrs):
        """
        Add options in list of (option, depth_delta) tuples, for nested rendering

        * +1 opens a child
        * -1 closes a child
        * unclosed children finish the list with (None, -1)
        """
        context = super().get_context(name, value, attrs)
        items = []
        depth = 0
        for _, options, _ in context["widget"]["optgroups"]:
            for option in options:
                wiki = getattr(option["value"], "instance", None)
                # Options come in tree order, so we only ever go down a level at a time
                target = min(getattr(wiki, "tree_depth", 0), depth + 1)
                while depth > target:
                    items.append((None, -1))
                    depth -= 1
                items.append((option, target - depth))
                depth = target
        items.extend([(None, -1)] * depth)

        context["widget"]["items"] = items
        return context


class SearchForm(forms.Form):
    q = forms.CharField(
        label="Query",
        widget=forms.TextInput(attrs={"placeholder": "Search"}),
    )
    active_wikis = WikiMultipleChoiceField(
        queryset=Wiki.objects.none(),
        widget=WikiCheckboxSelectMultiple(),
        required=False,
    )
    archived_wikis = WikiMultipleChoiceField(
        queryset=Wiki.objects.none(),
        widget=WikiCheckboxSelectMultiple(),
        required=False,
    )

    def __init__(self, *args, available_wikis=None, **kwargs):
        super().__init__(*args, **kwargs)
        if available_wikis is not None:
            self.fields["active_wikis"].queryset = available_wikis.active()
            self.fields["archived_wikis"].queryset = available_wikis.archived()

    def clean_q(self):
        q = self.cleaned_data["q"]
        q = q.strip()
        return q


class WikiForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)

        parent = self.fields["parent"]
        if app_settings.NESTED:
            # Nest inside wikis the user manages
            # Don't allow inside itself or its descendants
            # Keep the current parent so editing doesn't lose it.
            parents = (
                Wiki.objects.none() if user is None else Wiki.objects.can_manage(user)
            )
            if self.instance.pk:
                parents = parents.exclude(
                    Q(pk=self.instance.pk)
                    | Q(slug__startswith=f"{self.instance.slug}.")
                )
            if self.instance.parent_id:
                parents = Wiki.objects.filter(
                    Q(pk__in=parents.values("pk")) | Q(pk=self.instance.parent_id)
                )
            parent.queryset = parents
        else:
            # Not enabled - keep the wiki where it is
            parent.queryset = Wiki.objects.filter(pk=self.instance.parent_id)
            parent.disabled = True
            parent.widget = forms.HiddenInput()

    class Meta:
        model = Wiki
        field_classes = {"parent": WikiChoiceField}
        fields = [
            "title",
            "slug_part",
            "parent",
            "description",
            "logo",
            "archived",
            "perm_read",
            "perm_edit",
            "perm_manage",
            "markup_engine",
        ]


class WikiCreateForm(WikiForm):
    """
    Create a wiki; who can manage it is set from who creates it, not chosen
    """

    class Meta(WikiForm.Meta):
        fields = [f for f in WikiForm.Meta.fields if f != "perm_manage"]


class WikiUserPermissionForm(forms.ModelForm):
    class Meta:
        model = WikiUserPermission
        fields = ["user", "can_edit", "can_manage"]

    def __init__(self, *args, users, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["user"].queryset = users


WikiUserPermissionFormSet = inlineformset_factory(
    Wiki,
    WikiUserPermission,
    formset=FancyInlineFormSet,
    form=WikiUserPermissionForm,
    extra=1,
    can_delete=True,
)


def wiki_user_permission_formset_factory(wiki, manager, data=None):
    """
    Build the formset for per-user access to a wiki
    """
    # If the user isn't staff and LIST_USERS isn't True, limit the users they can see
    users = get_user_model().objects.all()
    if not (app_settings.LIST_USERS or manager.is_staff or manager.is_superuser):
        users = users.filter(
            Q(is_staff=True)
            | Q(is_superuser=True)
            | Q(pk__in=wiki.user_permissions.values("user"))
        )
    return WikiUserPermissionFormSet(data, instance=wiki, form_kwargs={"users": users})


class ApiKeyForm(forms.Form):
    ACCESS_ALL = "all"
    ACCESS_SPECIFIC = "specific"

    name = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={"placeholder": "eg My Desktop"}),
    )
    access_mode = forms.ChoiceField(
        choices=[
            (ACCESS_ALL, "Access all your wikis"),
            (ACCESS_SPECIFIC, "Access specific wikis"),
        ],
        widget=forms.RadioSelect,
        initial=ACCESS_SPECIFIC,
    )
    can_write = forms.BooleanField(
        required=False,
        initial=False,
        label="Allow write access (create, edit and delete)",
    )


class BaseWikiApiPermissionFormSet(FancyInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        # A new key for specific wikis needs at least one grant
        if not any(
            form.cleaned_data and not form.cleaned_data.get("DELETE")
            for form in self.forms
        ):
            raise ValidationError("Add at least one wiki")


def wiki_api_permission_formset_factory(user, data=None, instance=None):
    """
    Build the formset for restricting a new key to specific wikis

    Only offers wikis the user can read.
    """
    wikis = Wiki.objects.can_read(user)

    class WikiApiPermissionForm(forms.ModelForm):
        class Meta:
            model = WikiApiPermission
            fields = ["wiki", "can_write"]

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.fields["wiki"].queryset = wikis

    FormSet = inlineformset_factory(
        ApiKey,
        WikiApiPermission,
        formset=BaseWikiApiPermissionFormSet,
        form=WikiApiPermissionForm,
        extra=1,
        can_delete=True,
    )
    return FormSet(data, instance=instance)
