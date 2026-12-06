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


class SearchForm(forms.Form):
    q = forms.CharField(
        label="Query",
        widget=forms.TextInput(attrs={"placeholder": "Search"}),
    )
    active_wikis = forms.ModelMultipleChoiceField(
        queryset=Wiki.objects.none(),
        widget=forms.CheckboxSelectMultiple(),
        required=False,
    )
    archived_wikis = forms.ModelMultipleChoiceField(
        queryset=Wiki.objects.none(),
        widget=forms.CheckboxSelectMultiple(),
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
    class Meta:
        model = Wiki
        fields = [
            "title",
            "slug",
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
        initial=ACCESS_ALL,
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
        # A key with no wikis would not be restricted at all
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
