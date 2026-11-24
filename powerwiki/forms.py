from django import forms
from django.forms import inlineformset_factory
from fancy_formset import FancyInlineFormSet

from .models import Asset, Page, Wiki, WikiUserPermission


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


class ImportForm(forms.Form):
    file = forms.FileField(help_text="Zip containing wiki pages")
    wipe = forms.BooleanField(
        required=False,
        initial=False,
        help_text="Wipe the wiki first",
    )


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


WikiUserPermissionFormSet = inlineformset_factory(
    Wiki,
    WikiUserPermission,
    formset=FancyInlineFormSet,
    fields=["user", "can_edit", "can_manage"],
    extra=1,
    can_delete=True,
)
