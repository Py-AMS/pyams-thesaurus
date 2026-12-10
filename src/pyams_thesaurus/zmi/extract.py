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

"""PyAMS_thesaurus.zmi.extract module

This module provides extracts management components.
"""

from html import unescape

from pyramid.decorator import reify
from pyramid.events import subscriber
from pyramid.httpexceptions import HTTPNotFound
from pyramid.view import view_config
from zope.copy import copy
from zope.interface import Interface, Invalid, implementer

from myams_js.interfaces import ITableColumnUIConfiguration, IUIConfiguration
from myams_js.ui import UIComponentConfigurator, get_icon_name
from pyams_form.ajax import ajax_form_config
from pyams_form.field import Fields
from pyams_form.group import Group
from pyams_form.interfaces import DISPLAY_MODE
from pyams_form.interfaces.form import IAJAXFormRenderer, IAddForm, IDataExtractedEvent, IInnerSubForm
from pyams_layer.interfaces import IPyAMSLayer
from pyams_pagelet.pagelet import pagelet_config
from pyams_security.interfaces.base import VIEW_SYSTEM_PERMISSION
from pyams_skin.interfaces.view import IModalPage
from pyams_skin.interfaces.viewlet import IContentSuffixViewletManager
from pyams_skin.viewlet.actions import ContextAddAction
from pyams_table.interfaces import IColumn, IValues
from pyams_thesaurus.interfaces import ADMIN_THESAURUS_PERMISSION, MANAGE_THESAURUS_EXTRACT_PERMISSION
from pyams_thesaurus.interfaces.term import STATUS_ARCHIVED
from pyams_thesaurus.interfaces.thesaurus import IThesaurus, IThesaurusExtract, IThesaurusExtractInfo, \
    IThesaurusExtractRoles, IThesaurusExtracts, IThesaurusManager
from pyams_thesaurus.zmi.interfaces import IThesaurusContentView, IThesaurusExtractsTable, IThesaurusTermsTreeTable
from pyams_thesaurus.zmi.thesaurus import thesaurus_modal_form_title
from pyams_utils.adapter import ContextRequestViewAdapter, adapter_config
from pyams_utils.dict import camel_dict
from pyams_utils.factory import create_object, factory_config
from pyams_utils.interfaces.intids import IUniqueID
from pyams_utils.interfaces.tree import INode, ITree
from pyams_utils.registry import get_utility
from pyams_utils.traversing import get_parent
from pyams_utils.url import absolute_url
from pyams_viewlet.viewlet import ViewContentProvider, Viewlet, viewlet_config
from pyams_zmi.form import AdminModalAddForm, AdminModalDisplayForm, AdminModalEditForm
from pyams_zmi.helper.container import delete_container_element
from pyams_zmi.helper.event import get_json_table_refresh_event, get_json_table_row_add_event, \
    get_json_table_row_refresh_event
from pyams_zmi.interfaces import IAdminLayer
from pyams_zmi.interfaces.form import IFormTitle
from pyams_zmi.interfaces.table import IInnerTable, ITableElementEditor
from pyams_zmi.interfaces.viewlet import IToolbarViewletManager
from pyams_zmi.table import ActionColumn, IconColumn, InnerTableAdminView, JsActionColumn, NameColumn, Table, \
    TableElementEditor, TrashColumn, get_table_id
from pyams_zmi.ui.table import ActionColumnUIConfiguration, TrashColumnUIConfiguration

__docformat__ = 'restructuredtext'

from pyams_thesaurus import _  # pylint: disable=ungrouped-imports


#
# Thesaurus extracts table
#

@factory_config(IThesaurusExtractsTable)
class ThesaurusExtractsTable(Table):
    """Thesaurus extracts view"""

    @property
    def id(self):
        """Table id getter"""
        manager = get_parent(self.context, IThesaurus)
        return get_table_id(self, manager)

    prefix = 'extracts'

    css_classes = {
        'table': 'table table-striped table-hover table-sm datatable extracts'
    }

    @reify
    def data_attributes(self):
        attributes = super().data_attributes
        attributes['table'].update({
            'data-ams-order': '2,asc'
        })
        return attributes

    display_if_empty = True


@adapter_config(required=(IThesaurus, IAdminLayer, IThesaurusExtractsTable),
                provides=IValues)
class ThesaurusExtractsValues(ContextRequestViewAdapter):
    """Thesaurus extracts table values"""

    @property
    def values(self):
        """Extracts table values getter"""
        yield from IThesaurusExtracts(self.context).values()


@adapter_config(name='thesaurus-extracts.view',
                required=(IThesaurus, IAdminLayer, IThesaurusContentView),
                provides=IInnerTable)
class ThesaurusExtractsView(InnerTableAdminView, ViewContentProvider):
    """Thesaurus extracts view"""

    table_class = IThesaurusExtractsTable
    table_label = _("Thesaurus extracts")

    weight = 50

    @property
    def back_url(self):
        """Form back URL getter"""
        manager = get_utility(IThesaurusManager)
        return absolute_url(manager, self.request, 'admin#thesaurus-list.html')

    back_url_target = None


@adapter_config(name='tree',
                required=(IThesaurus, IAdminLayer, IThesaurusExtractsTable),
                provides=IColumn)
class ThesaurusExtractTreeColumn(ActionColumn):
    """Thesaurus extract tree column"""

    hint = _("Display extract terms")
    icon_class = 'fas fa-list-check'

    href = 'terms-view.html'
    weight = 1


@adapter_config(name='name',
                required=(IThesaurus, IAdminLayer, IThesaurusExtractsTable),
                provides=IColumn)
class ThesaurusExtractNameColumn(NameColumn):
    """Thesaurus extract name column"""


@adapter_config(name='color',
                required=(IThesaurus, IAdminLayer, IThesaurusExtractsTable),
                provides=IColumn)
class ThesaurusExtractColorColumn(IconColumn):
    """Thesaurus extract color column"""

    icon_class = 'fas fa-square'
    weight = 40

    def render_cell(self, item):
        return '<i class="fas fa-fw fa-square" style="color: #{};"></i>'.format(item.color)


@adapter_config(required=(ThesaurusExtractColorColumn, IAdminLayer),
                provides=ITableColumnUIConfiguration)
class ThesaurusExtractColorColumnUIConfiguration(ActionColumnUIConfiguration):
    """Thesaurus extract color column UI configuration"""

    def get_column_config(self, **kwargs):
        yield {
            'width': '16px',
            'data': None,
            'default_content': '',
            'actions': [
                {
                    'icon': get_icon_name(self.context.icon_class),
                    'style': f'color: #{{__actionColor::{self.context.id}}}'
                }
            ]
        }

    def get_cell_content(self, item, colspan):
        return {
            f'__actionColor::{self.context.id}': item.color
        }


@adapter_config(name='switch',
                required=(IThesaurus, IAdminLayer, IThesaurusExtractsTable),
                provides=IColumn)
class ThesaurusExtractVisibleSwitchColumn(JsActionColumn):
    """Thesaurus extract visible switch column"""

    icon_class = 'far fa-eye'
    hint = _("Show/hide extract")

    href = 'MyAMS.thesaurus.tree.switchExtract'
    modal_target = False

    weight = 50


@adapter_config(required=(ThesaurusExtractVisibleSwitchColumn, IAdminLayer),
                provides=ITableColumnUIConfiguration)
class ThesaurusExtractVisibleSwitchColumnUIConfiguration(ActionColumnUIConfiguration):
    """Thesaurus extract visible switch column UI configuration"""

    def get_column_config(self, **kwargs):
        thesaurus = get_parent(self.context.context, IThesaurus)
        terms_table = create_object(IThesaurusTermsTreeTable, context=thesaurus, request=self.request)
        yield {
            'width': '24px',
            'data': None,
            'default_content': '',
            'actions': [
                {
                    'type': 'emit',
                    'event': 'datatable:column:switch',
                    'row_toggle': f'__visible::{self.context.id}',
                    'icon': 'fa6/FaEyeSlash',
                    'class_name': 'btn btn-sm border-0 py-0 text-danger opacity-50',
                    'active_icon': 'fa6/FaEye',
                    'active_class_name': 'btn btn-sm border-0 py-0 text-primary',
                    'title': self.request.localizer.translate(_("Show/hide extract")),
                    'payload': {
                        'table_id': terms_table.id,
                        'column': f'{{__column::{self.context.id}}}',
                        'visible': f'{{__visible::{self.context.id}}}'
                    }
                }
            ]
        }

    def get_cell_content(self, item, colspan):
        """Column cell content getter"""
        return {
            f'__column::{self.context.id}': f'extract-{item.__name__}',
            f'__visible::{self.context.id}': True,
        }


@adapter_config(name='trash',
                required=(IThesaurus, IAdminLayer, IThesaurusExtractsTable),
                provides=IColumn)
class ThesaurusExtractTrashColumn(TrashColumn):
    """Thesaurus extract trash column"""

    object_data = {
        'ams-modules': 'container',
        'ams-delete-target': 'delete-extract.json'
    }

    permission = ADMIN_THESAURUS_PERMISSION


@adapter_config(required=(ThesaurusExtractTrashColumn, IAdminLayer),
                provides=ITableColumnUIConfiguration)
class ThesaurusExtractTrashColumnUIConfiguration(TrashColumnUIConfiguration):
    """Thesaurus extract trash column UI configuration"""

    def get_action_target(self, item):
        """Trash column cell action target getter"""
        thesaurus = get_parent(item, IThesaurus)
        return absolute_url(thesaurus, self.request, self.context.object_data.get('ams-delete-target'))


@view_config(name='delete-extract.json',
             context=IThesaurus,
             request_type=IPyAMSLayer, request_method='POST',
             permission=ADMIN_THESAURUS_PERMISSION,
             renderer='json')
def delete_thesaurus_extract(request):
    """Delete thesaurus extract"""
    result = delete_container_element(request,
                                      container_factory=IThesaurusExtracts,
                                      table_factory=IThesaurusExtractsTable,
                                      parent_intf=IThesaurus)
    result.setdefault('@myams.events', []).append(
            get_json_table_refresh_event(request.context, request, IThesaurusTermsTreeTable))
    return result


#
# Thesaurus extracts add forms
#

class IThesaurusExtractAddForm(IAddForm):
    """Thesaurus extract add form marker interface"""


@subscriber(IDataExtractedEvent, form_selector=IThesaurusExtractAddForm)
def handle_new_thesaurus_extract_data_extraction(event):
    """Handle new thesaurus extract data"""
    name = event.data['name']
    thesaurus = get_parent(event.form.context, IThesaurus)
    extracts = IThesaurusExtracts(thesaurus)
    if extracts.has_name(name):
        event.form.widgets.errors += (Invalid(_("Another extract is already "
                                                "registered with this name!")),)


@adapter_config(required=(IThesaurus, IAdminLayer, IThesaurusExtractAddForm),
                provides=IAJAXFormRenderer)
class ThesaurusExtractAddFormRenderer(ContextRequestViewAdapter):
    """Thesaurus extract add form AJAX renderer"""

    def render(self, changes):  # pylint: disable=no-self-use
        """AJAX form renderer"""
        if changes is None:
            return None
        thesaurus = get_parent(self.context, IThesaurus)
        return {
            'status': 'success',
            '@myams.events': [
                get_json_table_row_add_event(thesaurus, self.request,
                                             ThesaurusExtractsTable, changes),
                get_json_table_refresh_event(thesaurus, self.request, IThesaurusTermsTreeTable)
            ]
        }


#
# Extract add form
#

@viewlet_config(name='add-extract.menu',
                context=IThesaurus, layer=IAdminLayer, view=IThesaurusExtractsTable,
                manager=IToolbarViewletManager, weight=10,
                permission=ADMIN_THESAURUS_PERMISSION)
class ThesaurusExtractAddAction(ContextAddAction):
    """Thesaurus extract add action"""

    label = _("Add extract")
    href = 'add-extract.html'


@implementer(IThesaurusExtractAddForm)
class ThesaurusExtractAddFormMixin:
    """Thesaurus extract add form mixin"""

    subtitle = _("New thesaurus extract")


@ajax_form_config(name='add-extract.html',
                  context=IThesaurus, layer=IPyAMSLayer,
                  permission=ADMIN_THESAURUS_PERMISSION)
class ThesaurusExtractAddForm(ThesaurusExtractAddFormMixin, AdminModalAddForm):
    """Thesaurus extract add form"""

    legend = _("New extract properties")

    fields = Fields(IThesaurusExtract).omit('terms')
    content_factory = IThesaurusExtract

    def add(self, obj):
        extracts = IThesaurusExtracts(self.context)
        oid = IUniqueID(obj).oid
        extracts[oid] = obj


#
# Thesaurus extract clone form
#

@adapter_config(name='clone',
                required=(IThesaurus, IAdminLayer, IThesaurusExtractsTable),
                provides=IColumn)
class ThesaurusExtractCloneColumn(ActionColumn):
    """Thesaurus extract clone column"""

    hint = _("Clone thesaurus extract")
    icon_class = 'far fa-clone'

    href = 'clone-extract.html'
    permission = ADMIN_THESAURUS_PERMISSION

    weight = 100


@ajax_form_config(name='clone-extract.html',
                  context=IThesaurusExtract, layer=IPyAMSLayer,
                  permission=ADMIN_THESAURUS_PERMISSION)
class ThesaurusExtractCloneForm(ThesaurusExtractAddFormMixin, AdminModalAddForm):
    """Thesaurus extract clone form"""

    legend = _("New extract properties")

    fields = Fields(IThesaurusExtract).select('name')

    def create(self, data):
        return copy(self.context)

    def add(self, obj):
        oid = IUniqueID(obj).oid
        extracts = IThesaurusExtracts(self.context.__parent__)
        extracts[oid] = obj
        source = IThesaurusExtract(self.context)
        for term in source.terms or ():
            obj.add_term(term)


#
# Thesaurus extract edit form
#

@adapter_config(required=(IThesaurusExtract, IAdminLayer, Interface),
                provides=ITableElementEditor)
class ThesaurusExtractElementEditor(TableElementEditor):
    """Thesaurus extract element editor"""

    def __new__(cls, context, request, view):  # pylint: disable=unused-argument
        if not request.has_permission(MANAGE_THESAURUS_EXTRACT_PERMISSION, context=context):
            return None
        return TableElementEditor.__new__(cls)


@ajax_form_config(name='properties.html',
                  context=IThesaurusExtract, layer=IPyAMSLayer,
                  permission=MANAGE_THESAURUS_EXTRACT_PERMISSION)
class ThesaurusExtractEditForm(AdminModalEditForm):
    """Thesaurus extract edit form"""

    @property
    def subtitle(self):
        translate = self.request.localizer.translate
        return translate(_("Thesaurus extract: {}")).format(self.context.name)

    legend = _("Extract properties")

    fields = Fields(IThesaurusExtract).omit('terms')

    def update_widgets(self, prefix=None):
        super().update_widgets(prefix)
        name = self.widgets.get('name')
        if name is not None:
            name.mode = DISPLAY_MODE


@adapter_config(required=(IThesaurusExtract, IAdminLayer, IModalPage),
                provides=IFormTitle)
def thesaurus_extract_form_title(context, request, form):
    """Thesaurus extract form title"""
    thesaurus = get_parent(context, IThesaurus)
    return thesaurus_modal_form_title(thesaurus, request, form)


@adapter_config(required=(IThesaurusExtract, IAdminLayer, ThesaurusExtractEditForm),
                provides=IAJAXFormRenderer)
class ThesaurusExtractEditFormAJAXRenderer(ContextRequestViewAdapter):
    """Thesaurus extract edit form AJAX renderer"""

    def render(self, changes):
        """AJAX result renderer"""
        if not changes:
            return None
        thesaurus = get_parent(self.context, IThesaurus)
        events = [
            get_json_table_row_refresh_event(thesaurus, self.request,
                                             ThesaurusExtractsTable, self.context)
        ]
        if 'color' in changes.get(IThesaurusExtractInfo, ()):
            events.append(get_json_table_refresh_event(thesaurus, self.request, IThesaurusTermsTreeTable))
        return camel_dict({
            'status': 'success',
            '@myams.events': events
        })


@adapter_config(name='roles',
                required=(IThesaurusExtract, IAdminLayer, ThesaurusExtractEditForm),
                provides=IInnerSubForm)
class ThesaurusExtractRolesEditForm(Group):
    """Thesaurus extract roles edit form"""

    legend = _("Extract roles")

    fields = Fields(IThesaurusExtractRoles)

    def update_widgets(self, prefix=None, use_form_mode=True):
        super().update_widgets(prefix, use_form_mode)
        managers = self.widgets.get('managers')
        if managers is not None:
            if not self.request.has_permission(ADMIN_THESAURUS_PERMISSION, context=self.context):
                managers.mode = DISPLAY_MODE


#
# Thesaurus extract tree view
#

@pagelet_config(name='terms-view.html',
                context=IThesaurusExtract, layer=IPyAMSLayer,
                permission=VIEW_SYSTEM_PERMISSION)
class ThesaurusExtractTermsView(AdminModalDisplayForm):
    """Thesaurus extract terms view"""

    @property
    def subtitle(self):
        translate = self.request.localizer.translate
        return translate(_("Thesaurus extract: {}")).format(self.context.name)

    legend = _("Extract terms")
    modal_class = 'modal-xl'


@viewlet_config(name='extract-term',
                context=IThesaurusExtract, layer=IAdminLayer, view=ThesaurusExtractTermsView,
                manager=IContentSuffixViewletManager, weight=10,
                permission=VIEW_SYSTEM_PERMISSION)
class ThesaurusExtractTermsTree(Viewlet):
    """Thesaurus extract terms tree view"""

    @property
    def tree(self):
        """Terms tree content getter"""
        thesaurus = get_parent(self.context, IThesaurus)
        extract = self.context.__name__
        return [
            INode(node)
            for node in ITree(thesaurus).get_root_nodes()
            if extract in (node.extracts or ())
        ]


@adapter_config(required=(ThesaurusExtractTermsTree, IAdminLayer),
                provides=IUIConfiguration)
class ThesaurusExtractTermsTreeUIConfiguration(UIComponentConfigurator):
    """Thesaurus extract terms tree UI configuration"""

    def get_subterms(self, parent, extract):
        """Get sub-terms from given parent term"""
        for subterm in parent.specifics:
            if (subterm.status != STATUS_ARCHIVED) and extract in (subterm.extracts or ()):
                yield {
                    'value': subterm.label,
                    'label': subterm.alt or subterm.label,
                    'nodes': list(self.get_subterms(subterm, extract))
                }

    def to_ui_config(self, **kwargs):
        viewlet = self.context
        thesaurus = get_parent(viewlet.context, IThesaurus)
        translate = self.request.localizer.translate
        extract = viewlet.context.__name__
        roots = [
            term
            for term in thesaurus.get_top_terms(extract)
            if extract in (term.extracts or ())
        ]
        return {
            'sub_form_type': 'fieldset',
            'fieldset': {
                'legend': translate(viewlet.view.legend),
                'content': [
                    {
                        'type': 'form.tree-select',
                        "name": "form.widgets.extract-tags",
                        "label": None,
                        "mode": "input",
                        "required": False,
                        "disabled": None,
                        "read_only": True,
                        "default_value": [],
                        "label_cols": 'd-none',
                        "field_cols": 'col-12 px-2',
                        'props': {
                            'multiple': True,
                            'multi_list': True,
                            'value_type': 'array',
                            'collapsed': False
                        },
                        'options': [
                            {
                                'value': root.label,
                                'label': root.alt or root.label,
                                'nodes': list(self.get_subterms(root, extract))
                            }
                            for root in roots
                        ]
                    }
                ]
            }
        }


@view_config(name='get-nodes.json',
             context=IThesaurusExtract, request_type=IPyAMSLayer,
             permission=VIEW_SYSTEM_PERMISSION,
             renderer='json')
def get_extract_nodes(request):
    """Get thesaurus extract nodes"""
    label = request.get_param('term')
    if label:
        label = unescape(label)
    thesaurus = get_parent(request.context, IThesaurus)
    term = thesaurus.terms.get(label)
    if term is None:
        raise HTTPNotFound
    result = []
    request.context.get_nodes(term, result)
    return {
        'term': label,
        'nodes': result
    }
