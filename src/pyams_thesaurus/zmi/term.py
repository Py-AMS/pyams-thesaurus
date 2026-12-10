#
# Copyright (c) 2015-2021 Thierry Florac <tflorac AT ulthar.net>
# All Rights Reserved.
#
# This software is subject to the provisions of the Zope Public License,
# Version 2.1 (ZPL).  A copy of the ZPL should accompany this distribution.
# THIS SOFTWARE IS PROVIDED "AS IS" AND ANY AND ALL EXPRESS OR IMPLIED
# WARRANTIES ARE DISCLAIMED, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
# WARRANTIES OF TITLE, MERCHANTABILITY, AGAINST INFRINGEMENT, AND FITNESS
# FOR A PARTICULAR PURPOSE.
#

"""PyAMS_thesaurus.zmi.term module

This module provides all terms related management components.
"""

from zope.interface import alsoProvides

from myams_js.interfaces import IActionUIConfiguration
from pyams_form.ajax import ajax_form_config
from pyams_form.button import Buttons, handler
from pyams_form.field import Fields
from pyams_form.interfaces import DISPLAY_MODE
from pyams_form.interfaces.form import IAJAXFormRenderer
from pyams_layer.interfaces import IPyAMSLayer
from pyams_security.interfaces.base import VIEW_SYSTEM_PERMISSION
from pyams_skin.interfaces.view import IModalEditForm
from pyams_skin.schema.button import SubmitButton
from pyams_skin.viewlet.actions import ContextAddAction
from pyams_thesaurus.interfaces import MANAGE_THESAURUS_CONTENT_PERMISSION
from pyams_thesaurus.interfaces.term import IThesaurusTerm
from pyams_thesaurus.interfaces.thesaurus import IThesaurus
from pyams_thesaurus.zmi.interfaces import IThesaurusTermsTreeTable
from pyams_thesaurus.zmi.thesaurus import thesaurus_modal_form_title
from pyams_utils.adapter import ContextRequestViewAdapter, adapter_config
from pyams_utils.dict import camel_dict, merge_dict
from pyams_utils.factory import create_object, get_object_factory
from pyams_utils.interfaces.data import IObjectData
from pyams_utils.traversing import get_parent
from pyams_viewlet.viewlet import viewlet_config
from pyams_zmi.form import AdminModalAddForm, AdminModalEditForm
from pyams_zmi.helper.event import get_json_table_refresh_event, get_json_table_row_delete_event
from pyams_zmi.interfaces import IAdminLayer
from pyams_zmi.interfaces.form import IFormTitle, IModalEditFormButtons, check_submit_button
from pyams_zmi.interfaces.table import ITableElementEditor
from pyams_zmi.interfaces.viewlet import IToolbarViewletManager
from pyams_zmi.table import TableElementEditor, get_row_id, get_table_id
from pyams_zmi.ui.button import FormActionUIConfiguration
from pyams_zmi.ui.table import get_row_data

__docformat__ = 'restructuredtext'

from pyams_thesaurus import _  # pylint: disable=ungrouped-imports


def get_table_rows(table, parent, term):
    """Get table rows for term and its parents"""
    rows = []
    for subterm in parent.specifics:
        row = table.setup_row(subterm)
        row_data = get_row_data(table, row)
        if subterm in term.get_parents():
            row_data['__expanded'] = True
            row_data['__children'] = get_table_rows(table, subterm, term)
        rows.append(row_data)
    return rows


@viewlet_config(name='add-term.menu',
                context=IThesaurus, layer=IAdminLayer, view=IThesaurusTermsTreeTable,
                manager=IToolbarViewletManager, weight=10,
                permission=MANAGE_THESAURUS_CONTENT_PERMISSION)
class ThesaurusTermAddAction(ContextAddAction):
    """Term add menu"""

    label = _("Add term")
    href = 'add-term.html'


@ajax_form_config(name='add-term.html',
                  context=IThesaurus, layer=IPyAMSLayer,
                  permission=MANAGE_THESAURUS_CONTENT_PERMISSION)
class ThesaurusTermAddForm(AdminModalAddForm):
    """Term add form"""

    subtitle = _("New term")
    legend = _("New term properties")

    fields = Fields(IThesaurusTerm).select('label', 'alt', 'definition', 'note', 'generic',
                                           'associations', 'usage', 'extensions',
                                           'status', 'created')
    content_factory = IThesaurusTerm

    def update_widgets(self, prefix=None):
        super().update_widgets(prefix)
        for name in ('generic', 'associations', 'usage'):
            if name in self.widgets:
                self.widgets[name].thesaurus_name = self.context.name

    def create(self, data):
        factory = get_object_factory(self.content_factory)
        if factory is not None:
            return factory(data.get('label'))
        raise NotImplementedError

    def update_content(self, obj, data):
        changes = super().update_content(obj, data)
        generic = obj.generic
        usage = obj.usage
        if (generic is None) and (usage is None):
            IThesaurus(self.context).top_terms += [obj]
        else:
            if generic is not None:
                generic.specifics += [obj]
            elif usage is not None:
                usage.used_for += [obj]
        return changes

    def add(self, obj):
        self.context.terms[obj.label] = obj


@adapter_config(required=(IThesaurus, IAdminLayer, ThesaurusTermAddForm),
                provides=IAJAXFormRenderer)
class ThesaurusTermAddFormRenderer(ContextRequestViewAdapter):
    """Thesaurus term add form AJAX renderer"""

    def render(self, changes):  # pylint: disable=no-self-use
        """JSON form renderer"""
        if changes is None:
            return None
        term = IThesaurusTerm(changes)
        if term.generic is None:
            return {
                'status': 'success',
                '@myams.events': [
                    get_json_table_refresh_event(self.context, self.request, IThesaurusTermsTreeTable)
                ]
            }
        thesaurus = get_parent(term, IThesaurus)
        table = create_object(IThesaurusTermsTreeTable, context=thesaurus, request=self.request)
        table.update()
        parent = term.get_parents()[-1]
        return camel_dict({
            'status': 'success',
            '@myams.events': [{
                'type': 'datatable:tree:expand',
                'payload': {
                    'table_id': get_table_id(table),
                    'node_id': get_row_id(table, parent),
                    'rows': get_table_rows(table, parent, term),
                    'highlight': get_row_id(table, term),
                    'highlight_duration': 0,
                    'scroll': True
                }
            }]
        })


@adapter_config(required=(IThesaurusTerm, IAdminLayer, IModalEditForm),
                provides=IFormTitle)
def thesaurus_term_form_title(context, request, form):
    """Thesaurus term form title getter"""
    thesaurus = get_parent(context, IThesaurus)
    return thesaurus_modal_form_title(thesaurus, request, form)


def check_delete_button(form):
    """Submit button checker"""
    if not check_submit_button(form):
        return False
    return form.context.is_deletable()


class IThesaurusTermEditFormButtons(IModalEditFormButtons):
    """Thesaurus term edit form buttons interface"""

    delete = SubmitButton(name='delete',
                          title=_("Delete term"),
                          condition=check_delete_button)


@adapter_config(required=(IThesaurusTerm, IAdminLayer, IThesaurusTermsTreeTable),
                provides=ITableElementEditor)
class ThesaurusTermTableElementEditor(TableElementEditor):
    """Thesaurus term table element editor"""

    modal_target = True


@ajax_form_config(name='properties.html',
                  context=IThesaurusTerm, layer=IPyAMSLayer,
                  permission=VIEW_SYSTEM_PERMISSION)
class ThesaurusTermEditForm(AdminModalEditForm):
    """Thesaurus term edit form"""

    @property
    def subtitle(self):
        translate = self.request.localizer.translate
        return translate(_("Term: {}")).format(self.context.label)

    legend = _("Thesaurus term properties")

    buttons = Buttons(IThesaurusTermEditFormButtons).select('apply', 'delete', 'close')
    fields = Fields(IThesaurusTerm).select('label', 'alt', 'definition', 'note', 'generic',
                                           'specifics', 'associations', 'usage',
                                           'used_for', 'extracts', 'extensions', 'status',
                                           'created', 'modified')

    generic_changed = False
    usage_changed = False

    def update_actions(self):
        """Actions update"""
        super().update_actions()
        delete_action = self.actions.get('delete')
        if delete_action is not None:
            delete_action.add_class('btn-danger order-first me-auto')
            delete_action.add_class('submit')
            delete_action.object_data = {
                'ams-click-handler': 'MyAMS.form.submitForm'
            }
            alsoProvides(delete_action, IObjectData)

    def update_widgets(self, prefix=None):
        """Widgets update"""
        super().update_widgets(prefix)
        thesaurus = get_parent(self.context, IThesaurus)
        for name in ('generic', 'specifics', 'associations', 'usage', 'used_for'):
            if name in self.widgets:
                self.widgets[name].thesaurus_name = thesaurus.name
        for name in ('specifics', 'used_for', 'extracts', 'created'):
            if name in self.widgets:
                self.widgets[name].mode = DISPLAY_MODE

    @handler(IThesaurusTermEditFormButtons['delete'])
    def handle_delete(self, action):
        """Delete term"""
        term = IThesaurusTerm(self.context)
        parent = get_parent(term, IThesaurus) if term.generic is None else term.generic
        thesaurus = get_parent(term, IThesaurus)
        if thesaurus is not None:
            event = get_json_table_row_delete_event(thesaurus, self.request, IThesaurusTermsTreeTable, term)
            thesaurus.remove_term(term)
            self.finished_state.update({
                'action': action,
                'changes': {
                    'parent': parent,
                    'event': event
                }
            })

    @handler(IThesaurusTermEditFormButtons['apply'])
    def handle_apply(self, action):
        """Apply action button handler"""
        super().handle_apply(self, action)

    def apply_changes(self, data):  # pylint: disable=too-many-branches
        """Apply term changes"""
        term = self.context
        thesaurus = get_parent(term, IThesaurus)
        old_label = term.label
        old_generic = term.generic
        old_usage = term.usage
        changes = super().apply_changes(data)
        # Move term if label changed
        # Update term location to avoid changing internal ID
        if 'label' in changes.get(IThesaurusTerm, ()):
            thesaurus.replace_term(old_label, term)
        # Check modifications
        self.generic_changed = old_generic != term.generic
        self.usage_changed = old_usage != term.usage
        # Check generic change
        if self.generic_changed:
            if old_generic is not None:
                # Add a previous generic?
                # => remove term from list of previous term's specifics
                specifics = old_generic.specifics
                if term in specifics:
                    specifics.remove(term)
                    old_generic.specifics = specifics
            else:
                # No previous generic?
                # => remove term from thesaurus top terms
                top_terms = thesaurus.top_terms
                if term in top_terms:
                    top_terms.remove(term)
                    thesaurus.top_terms = top_terms
            # Check new value
            if term.generic is None:
                # No generic and not a synonym?
                # => add term to top terms
                if (term.usage is None) and (term not in thesaurus.top_terms):
                    thesaurus.top_terms += [term, ]
            else:
                # New generic?
                # => add term to generic specific terms
                if term not in term.generic.specifics:
                    term.generic.specifics += [term, ]
        # Check usage change
        if self.usage_changed:
            if old_usage is not None:
                # Add previous usage term?
                # => update used_for
                used_for = old_usage.used_for
                if term in used_for:
                    used_for.remove(term)
                    old_usage.used_for = used_for
            # Check new term usage
            if term.usage is None:
                # No usage
                # => maybe a top term...
                if (term.generic is None) and (term not in thesaurus.top_terms):
                    thesaurus.top_terms += [term, ]
            else:
                # Term usage?
                # => remove term from top terms
                top_terms = thesaurus.top_terms
                if term in top_terms:
                    top_terms.remove(term)
                    thesaurus.top_terms = top_terms
                # Add term to usage synonyms
                if term not in term.usage.used_for:
                    term.usage.used_for += [term, ]
        return changes


@adapter_config(name='delete',
                required=(IThesaurusTerm, IAdminLayer, ThesaurusTermEditForm),
                provides=IActionUIConfiguration)
class ThesaurusTermDeleteActionUIConfiguration(FormActionUIConfiguration):
    """Thesaurus term delete action UI configuration"""

    def __init__(self, context, request, form):
        super().__init__(context, request, form, 'delete')

    button_type = 'submit'

    def get_button_config(self, action):
        translate = self.request.localizer.translate
        return merge_dict({
            "confirm": {
                "title": translate(_("Delete term?")),
                "message": translate(_("Do you really want to delete thesaurus term '{form.widgets.label}'?\n"
                                       "This action cannot be undone!"))
            }
        }, super().get_button_config(action))


@adapter_config(name='delete',
                required=(IThesaurusTerm, IAdminLayer, ThesaurusTermEditForm),
                provides=IAJAXFormRenderer)
class ThesaurusTermDeleteFormRenderer(ContextRequestViewAdapter):
    """Thesaurus term edit form delete renderer"""

    def render(self, changes):
        """AJAX edit form renderer on delete action"""
        if changes is None:
            return None
        thesaurus = get_parent(changes, IThesaurus)
        translate = self.request.localizer.translate
        return {
            'status': 'success',
            '@myams.message': translate(_("Thesaurus term was deleted successfully.")),
            '@myams.events': [
                get_json_table_refresh_event(thesaurus, self.request, IThesaurusTermsTreeTable)
                    if IThesaurus.providedBy(changes) else changes.get('event')
            ]
        }


@adapter_config(name='apply',
                required=(IThesaurusTerm, IAdminLayer, ThesaurusTermEditForm),
                provides=IAJAXFormRenderer)
class ThesaurusTermEditFormRenderer(ContextRequestViewAdapter):
    """Thesaurus term edit form renderer on apply action"""

    def render(self, changes):
        """AJAX edit form renderer"""
        if changes is None:
            return None
        term = self.context
        thesaurus = get_parent(term, IThesaurus)
        table = create_object(IThesaurusTermsTreeTable, context=thesaurus, request=self.request)
        table.update()
        parent = term if term.generic is None else term.get_parents()[-1]
        return camel_dict({
            'status': 'success',
            '@myams.events': [{
                'type': 'datatable:tree:expand',
                'payload': {
                    'table_id': get_table_id(table),
                    'node_id': get_row_id(table, parent),
                    'rows': get_table_rows(table, parent, term)
                }
            }]
        })
