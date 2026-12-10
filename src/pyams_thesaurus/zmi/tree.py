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

"""PyAMS_thesaurus.zmi.tree module

This module defines components which are used to manage thesaurus terms tree.
"""

import json
from datetime import datetime, timezone
from html import unescape

from pyramid.decorator import reify
from pyramid.httpexceptions import HTTPBadRequest, HTTPForbidden, HTTPNotFound
from pyramid.location import lineage
from pyramid.view import view_config
from transaction.interfaces import ITransactionManager
from zope.interface import implementer
from zope.intid import IIntIds

from myams_js.interfaces import IContentUIConfiguration, ITableColumnUIConfiguration, IUIConfiguration
from myams_js.ui import FieldMapping, get_icon_name, ui_config
from pyams_layer.interfaces import IPyAMSLayer
from pyams_layer.skin import apply_skin
from pyams_pagelet.pagelet import pagelet_config
from pyams_scheduler.interfaces import IScheduler
from pyams_scheduler.interfaces.task import IDateTaskScheduling, SCHEDULER_TASK_DATE_MODE, TASK_STATUS_OK
from pyams_scheduler.task import Task
from pyams_security.interfaces.base import VIEW_SYSTEM_PERMISSION
from pyams_skin.viewlet.menu import MenuItem
from pyams_table.interfaces import IColumn, IValues
from pyams_table.table import name_column
from pyams_thesaurus.interfaces import MANAGE_THESAURUS_CONTENT_PERMISSION, \
    MANAGE_THESAURUS_EXTRACT_PERMISSION, REST_TERMS_SEARCH_PATH, REST_TERMS_SEARCH_ROUTE
from pyams_thesaurus.interfaces.extension import IThesaurusTermExtension
from pyams_thesaurus.interfaces.term import IThesaurusTerm
from pyams_thesaurus.interfaces.thesaurus import IThesaurus, IThesaurusExtracts, IThesaurusReorderTask
from pyams_thesaurus.zmi.interfaces import IThesaurusContentView, IThesaurusTermsTreeMenu, IThesaurusTermsTreeTable, \
    IThesaurusTermsTreeView
from pyams_thesaurus.zmi.term import get_table_rows
from pyams_utils.adapter import ContextRequestViewAdapter, adapter_config
from pyams_utils.dict import camel_dict, merge_dict
from pyams_utils.factory import create_object, factory_config
from pyams_utils.interfaces.progress import FINISHED_PROGRESS_STATUS, RUNNING_PROGRESS_STATUS
from pyams_utils.interfaces.traversing import IPathElements
from pyams_utils.interfaces.tree import INode, ITree
from pyams_utils.progress import get_progress_id, init_progress_status, set_progress_status
from pyams_utils.registry import get_utility, query_utility
from pyams_utils.request import check_request
from pyams_utils.timezone import tztime
from pyams_utils.traversing import get_parent
from pyams_utils.url import absolute_url
from pyams_viewlet.manager import viewletmanager_config
from pyams_viewlet.viewlet import EmptyViewlet, ViewContentProvider, viewlet_config
from pyams_zmi.helper.event import get_json_table_refresh_event, get_json_table_row_refresh_event
from pyams_zmi.interfaces import IAdminLayer
from pyams_zmi.interfaces.table import IInnerTable
from pyams_zmi.interfaces.viewlet import IContentManagementMenu, IContextActionsDropdownMenu, IToolbarViewletManager
from pyams_zmi.skin import AdminSkin
from pyams_zmi.table import ActionColumn, IconColumn, InnerTableAdminView, MultipleTablesAdminView, NameColumn, Table, \
    get_row_id, get_table_id
from pyams_zmi.ui.action import get_json_navigation_event
from pyams_zmi.ui.table import ActionColumnUIConfiguration, ColumnContentUIConfiguration, TableContentUIConfiguration, \
    get_row_data
from pyams_zmi.ui.widget import BaseWidgetUIConfiguration
from pyams_zmi.utils import get_object_label
from pyams_zmi.zmi.viewlet.menu import NavigationMenuItem

__docformat__ = 'restructuredtext'

from pyams_thesaurus import _  # pylint: disable=ungrouped-imports


@viewletmanager_config(name='terms-tree.menu',
                       context=IThesaurus, layer=IAdminLayer,
                       manager=IContentManagementMenu, weight=20,
                       provides=IThesaurusTermsTreeMenu,
                       permission=VIEW_SYSTEM_PERMISSION)
class ThesaurusTermsTreeMenu(NavigationMenuItem):
    """Thesaurus terms tree menu"""

    label = _("Terms tree")
    icon_class = 'fas fa-tags'

    href = '#terms-view.html'


@pagelet_config(name='terms-view.html',
                context=IThesaurus, layer=IPyAMSLayer,
                permission=VIEW_SYSTEM_PERMISSION)
@implementer(IThesaurusContentView)
class ThesaurusContentView(MultipleTablesAdminView):
    """Thesaurus terms and extracts view"""
    
    header_label = _("Thesaurus terms")
    table_label = _("Thesaurus terms")


#
# Thesaurus terms tree view
#

class ThesaurusExtensionColumn(ActionColumn):
    """Thesaurus extension column"""

    def __init__(self, context, request, table, extension_name, extension):
        super().__init__(context, request, table)
        self.extension_name = extension_name
        self.extension = extension

    def get_value(self, item):
        return self.extension


@adapter_config(required=(ThesaurusExtensionColumn, IAdminLayer),
                provides=ITableColumnUIConfiguration)
class ThesaurusExtensionColumnUIConfiguration(ActionColumnUIConfiguration):
    """Thesaurus extension column UI configuration"""

    def get_column_config(self, **kwargs):
        column = self.context
        translate = self.request.localizer.translate
        yield {
            'width': '24px',
            'data': f'extension-{column.extension}',
            'default_content': '',
            'actions': [
                {
                    'title': translate(column.extension.label),
                    'icon': f'{{__actionIcon::{column.id}}}',
                    'style': f'opacity: {{__actionOpacity::{column.id}}};',
                    'type': f'{{__actionType::{column.id}}}',
                    'method': f'{{__actionMethod::{column.id}}}',
                    'target': f'{{__actionTarget::{column.id}}}',
                    'payload': {
                        'term': f'{{__term}}',
                        'extension': f'{{__extension::{column.id}}}'
                    }
                }
            ]
        }

    def get_cell_content(self, item, colspan):
        extension = self.context.extension
        extension_name = self.context.extension_name
        if extension_name in (item.extensions or ()):
            target = absolute_url(item, self.request, extension.target_view)
            target_type = 'modal'
            target_method = 'GET'
            opacity = 1.0
        else:
            target = absolute_url(get_parent(self.context.context, IThesaurus), self.request, 'switch-extension.json')
            target_type = 'api'
            target_method = 'POST'
            opacity = 0.5
        result = {
            f'__term': item.label,
            f'__extension::{self.context.id}': extension_name,
            f'__actionIcon::{self.context.id}': get_icon_name(self.context.extension.icon_css_class),
            f'__actionTarget::{self.context.id}': target,
            f'__actionType::{self.context.id}': target_type,
            f'__actionMethod::{self.context.id}': target_method,
            f'__actionOpacity::{self.context.id}': opacity
        }
        return result


class ThesaurusExtractColumn(IconColumn):
    """Thesaurus extract column"""

    icon_class = 'fas fa-square'
    disabled_icon_class = 'fas fa-reg-square'

    def __init__(self, context, request, table, extract):
        super().__init__(context, request, table)
        self.extract = extract

    def get_value(self, item):
        return self.extract.get_term(item)


@adapter_config(required=(ThesaurusExtractColumn, IAdminLayer),
                provides=ITableColumnUIConfiguration)
class ThesaurusExtractColumnUIConfiguration(ActionColumnUIConfiguration):
    """Thesaurus extract column UI configuration"""

    def get_column_config(self, **kwargs):
        column = self.context
        yield {
            'width': '16px',
            'data': f'extract-{column.extract.__name__}',
            'default_content': '',
            'actions': [
                {
                    'title': column.extract.name,
                    'class_name': 'btn btn-sm border-0 p-0',
                    'icon': f'{{__actionIcon::{column.id}}}',
                    'style': f'color: #{{__actionColor::{column.id}}}',
                    'type': 'api',
                    'method': 'POST',
                    'target': f'{{__actionTarget::{column.id}}}',
                    'payload': {
                        'term': f'{{__term}}',
                        'extract': f'{{__extract::{column.id}}}'
                    }
                }
            ]
        }

    def get_cell_content(self, item, colspan):
        extract_name = self.context.extract.__name__
        target = None
        thesaurus = get_parent(self.context.context, IThesaurus)
        if extract_name in (item.extracts or ()):
            icon = get_icon_name(self.context.icon_class)
            color = self.context.extract.color
            target = absolute_url(thesaurus, self.request, 'switch-extract.json')
        else:
            if item.generic is None:
                icon = get_icon_name(self.context.disabled_icon_class)
                color = self.context.extract.color
                target = absolute_url(thesaurus, self.request, 'switch-extract.json')
            else:
                parent = item.generic
                if extract_name in (parent.extracts or ()):
                    icon = get_icon_name(self.context.disabled_icon_class)
                    color = self.context.extract.color
                    target = absolute_url(thesaurus, self.request, 'switch-extract.json')
                else:
                    icon = get_icon_name(self.context.icon_class)
                    color = 'ccc'
        result = {
            f'__term': item.label,
            f'__extract::{self.context.id}': extract_name,
            f'__actionIcon::{self.context.id}': icon,
            f'__actionColor::{self.context.id}': color
        }
        if target is not None:
            result[f'__actionTarget::{self.context.id}'] = target
        return result


@viewlet_config(name='terms-tree-finder.viewlet',
                context=IThesaurus, layer=IAdminLayer, view=IThesaurusTermsTreeTable,
                manager=IToolbarViewletManager, weight=5)
class ThesaurusTermsTreeFinder(EmptyViewlet):
    """Thesaurus terms tree finder view"""


@adapter_config(required=(ThesaurusTermsTreeFinder, IAdminLayer),
                provides=IUIConfiguration)
class ThesaurusTermsTreeFinderUIConfiguration(BaseWidgetUIConfiguration):
    """Thesaurus terms tree finder UI configuration"""

    widget_type = 'form.react-select'

    def to_ui_config(self, **kwargs):
        thesaurus = self.context.context
        request = self.request
        translate = request.localizer.translate
        return {
            'component': 'form.dynamic',
            'props': {
                'config': {
                    'id': 'term-finder',
                    'action': absolute_url(thesaurus, request, 'find-term.json'),
                    'auto_focus': False,
                    'label_cols': 'd-none',
                    'field_cols': 'col-12',
                    'content': [{
                        'type': self.widget_type,
                        'name': 'term',
                        'label': translate(_("Search term")),
                        'placeholder': translate(_("Search a term...")),
                        'props': {
                            'class_name': 'mb-md-0',
                            'empty_value': '',
                            'is_multi': False,
                            'is_searchable': True,
                            'is_clearable': True,
                            'load_options_url': f"{request.registry.settings.get(
                                    f'{REST_TERMS_SEARCH_ROUTE}_route.path', REST_TERMS_SEARCH_PATH)}"
                                    f"?thesaurus_name={thesaurus.name}&term={{query}}",
                            'debounce_ms': 250,
                            'width': 300
                        },
                        'reactions': [{
                            'condition': {
                                'operator': 'truthy'
                            },
                            'action': {
                                'type': 'api',
                                'method': 'POST',
                                'target': f"{absolute_url(thesaurus, request, 'find-term.json')}",
                                'payload': {
                                    'term': '{value}'
                                }
                            }
                        }]
                    }]
                }
            }
        }


@factory_config(IThesaurusTermsTreeTable)
class ThesaurusTermsTreeTable(Table):
    """Thesaurus terms tree table"""

    @property
    def id(self):
        """Table id getter"""
        manager = get_parent(self.context, IThesaurus)
        return get_table_id(self, manager)

    prefix = 'terms'
    permission = MANAGE_THESAURUS_CONTENT_PERMISSION
    display_if_empty = True

    sort_on = None
    can_sort = False

    @property
    def css_classes(self):
        classes = super().css_classes.copy()
        classes.update({
            'tr.selected': lambda item: 'bg-secondary' if item is self.context else ''
        })
        return classes

    @reify
    def data_attributes(self):
        attributes = super().data_attributes
        attributes.setdefault('table', {}).update({
            'data-searching': 'false',
            'data-length-change': 'false',
            'data-info': 'false',
            'data-paging': 'false',
        })
        return attributes

    def setup_columns(self):
        cols = super().setup_columns()
        thesaurus = get_parent(self.context, IThesaurus)
        for index, (name, extract) in enumerate(self.request.registry.getUtilitiesFor(IThesaurusTermExtension)):
            col = ThesaurusExtensionColumn(thesaurus, self.request, self, name, extract)
            col.weight = index + 50
            cols.append(name_column(col, f'extension-{name}'))
        extracts = IThesaurusExtracts(thesaurus)
        for index, extract in enumerate(sorted(extracts.values(), key=lambda x: x.name)):
            col = ThesaurusExtractColumn(thesaurus, self.request, self, extract)
            col.weight = index + 100
            cols.append(name_column(col, f'extract-{extract.__name__}'))
        return cols


@adapter_config(required=(IThesaurus, IAdminLayer, IThesaurusTermsTreeTable),
                provides=IValues)
@adapter_config(required=(IThesaurusTerm, IAdminLayer, IThesaurusTermsTreeTable),
                provides=IValues)
class ThesaurusTermsTreeTableValues(ContextRequestViewAdapter):
    """Thesaurus terms tree table values"""

    @property
    def values(self):

        def get_tree_values(context, term, result):
            """Inner tree values getter"""
            if term not in result:
                result.append(term)
            if IThesaurusTerm.providedBy(term) and (term in lineage(context)):
                for subterm in term.specifics:
                    get_tree_values(context, subterm, result)
            return result

        thesaurus = get_parent(self.context, IThesaurus)
        values = []
        for term in thesaurus.top_terms:
            values.append(term)
            if IThesaurusTerm.providedBy(term):
                get_tree_values(self.context, term, values)
        yield from values


@adapter_config(required=(IThesaurusTermsTreeTable, IAdminLayer),
                provides=IContentUIConfiguration)
class ThesaurusTermsListTableUIConfiguration(TableContentUIConfiguration):
    """Thesaurus terms list table UI configuration"""

    def to_ui_config(self, **kwargs):
        thesaurus = get_parent(self.table.context, IThesaurus)
        can_drag = self.request.has_permission(MANAGE_THESAURUS_CONTENT_PERMISSION, context=thesaurus)
        result = merge_dict({
            'props': {
                'tree': {
                    'fields': {
                        'api_id': '__nodeId',
                        'parent': '__parentId',
                        'has_children': '__hasChildren',
                        'expanded': '__expanded',
                        'children': '__children',
                        'draggable': '__draggable',
                        'accepts_children': '__acceptsChildren',
                        'accepts': '__accepts',
                        'node_type': '__nodeType'
                    },
                    'children_url': f"{{__location}}/get-child-terms.json",
                    'children_method': 'GET',
                    'reload_on_expand': True,
                    'drag_drop': can_drag,
                    'move_url': absolute_url(thesaurus, self.request, 'move-term.json'),
                    'move_method': 'POST',
                    'draggable': can_drag,
                    'accepts_children': True,
                    'root_accepts': True,
                    'auto_expand_delay': 500,
                    'indent': '1.4rem'
                }
            }
        }, super().to_ui_config(**kwargs))
        try:
            index = result['props'].get('extensions', []).index('rowreorder')
        except ValueError:
            pass
        else:
            del result['props']['extensions'][index]
            del result['props']['options']['row_reorder']
            del result['props']['event_actions']['row_reorder']
        return result


@adapter_config(name='label',
                required=(IThesaurus, IAdminLayer, IThesaurusTermsTreeTable),
                provides=IColumn)
@adapter_config(name='label',
                required=(IThesaurusTerm, IAdminLayer, IThesaurusTermsTreeTable),
                provides=IColumn)
class ThesaurusTermsTreeNameColumn(NameColumn):
    """Thesaurus terms tree name column"""

    i18n_header = _("Label")
    sortable = 'true'

    css_classes = {
        'td': 'text-truncate'
    }
    
    def get_value(self, obj):
        return get_object_label(obj, self.request)


@adapter_config(required=(ThesaurusTermsTreeNameColumn, IAdminLayer),
                provides=ITableColumnUIConfiguration)
class ThesaurusTermsTreeNameColumnUIConfiguration(ColumnContentUIConfiguration):
    """Thesaurus terms tree name column UI configuration"""
    
    def get_column_config(self, **kwargs):
        for result in super().get_column_config(**kwargs):
            yield merge_dict({
                'tree_toggle': True
            }, result)
    
    def get_cell_content(self, item, colspan):
        intids = get_utility(IIntIds)
        column = self.context
        css_class = column.table.get_css_class('tr.selected', item=item,
                                               render_class_attr=False)
        if item.status == 'archived':
            css_class += ' text-decoration-line-through'
        return merge_dict({
            self.context.id: self.context.get_value(item),
            '^DT_RowClass^': css_class,
            '__expanded': item in lineage(self.context.table.context),
            '__nodeId': intids.queryId(item),
            '__location': absolute_url(item, self.request),
            '__parentId': intids.queryId(item.generic),
            '__hasChildren': len(item.specifics) > 0,
            '__acceptsChildren': IThesaurusTerm.providedBy(item),
        }, super().get_cell_content(item, colspan))


@adapter_config(name='terms-tree.view',
                required=(IThesaurus, IAdminLayer, IThesaurusContentView),
                provides=IInnerTable)
@implementer(IThesaurusTermsTreeView)
class ThesaurusTermsTreeView(InnerTableAdminView, ViewContentProvider):
    """Thesaurus terms tree view"""

    table_class = IThesaurusTermsTreeTable
    table_label = _("Terms tree view")

    weight = 100

    @property
    def extracts(self):
        """Thesaurus extracts getter"""
        return IThesaurusExtracts(self.context)

    @property
    def tree(self):
        """Terms tree root nodes getter"""
        return [
            INode(node)
            for node in ITree(self.context).get_root_nodes()
        ]

    @property
    def search_query_params(self):
        """Terms search query params getter"""
        return json.dumps({
            'thesaurus_name': self.context.name
        })


@view_config(name='get-child-terms.json',
             context=IThesaurusTerm,
             request_type=IPyAMSLayer,
             permission=VIEW_SYSTEM_PERMISSION,
             renderer='json')
def get_thesaurus_nodes(request):
    """Get thesaurus nodes"""
    apply_skin(request, AdminSkin)
    table = ThesaurusTermsTreeTable(request.context, request)
    table.update()
    result = []
    for subterm in request.context.specifics:
        row = table.setup_row(subterm)
        result.append(get_row_data(table, row))
    return camel_dict({
        'status': 'success',
        'rows': result
    })


@view_config(name='find-term.json',
             context=IThesaurus,
             request_type=IPyAMSLayer, request_method='POST',
             permission=VIEW_SYSTEM_PERMISSION,
             renderer='json')
def find_term(request):
    """Find a thesaurus term"""
    label = request.get_param('term')
    if label:
        label = unescape(label)
    term = request.context.terms.get(label)
    if term is None:
        raise HTTPNotFound
    # open modal for a synonym term
    if term.usage is not None:
        return camel_dict({
            'status': 'success',
            '@myams.events': [
                get_json_navigation_event('modal',
                                          target=absolute_url(term, request, 'properties.html'))
            ]
        })
    # prepare tree refresh
    apply_skin(request, AdminSkin)
    thesaurus = request.context
    if term.generic is None:
        parent = term
    else:
        parent = term.get_parents()[-1]
    table = create_object(IThesaurusTermsTreeTable, context=thesaurus, request=request)
    table.update()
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


@view_config(name='move-term.json',
             context=IThesaurus, request_type=IPyAMSLayer,
             permission=MANAGE_THESAURUS_CONTENT_PERMISSION,
             renderer='json')
def move_term(request):
    """Move a term into thesaurus tree"""
    apply_skin(request, AdminSkin)
    translate = request.localizer.translate
    intids = get_utility(IIntIds)
    # extract context ID and path
    thesaurus = request.context
    thesaurus_id = intids.queryId(thesaurus)
    # extract request parameters
    node_id = request.get_param('nodeId', type=int, nullable=True)
    old_parent_id = request.get_param('oldParentId', type=int, nullable=True)
    new_parent_id = request.get_param('newParentId', type=int, nullable=True)
    index = request.get_param('index', type=int)
    # check parameters
    if not node_id:
        return {
            'status': 'error',
            '@myams.message': translate(_("Missing node ID parameter"))
        }
    node = intids.queryObject(node_id)
    if node is None:
        return {
            'status': 'error',
            '@myams.message': translate(_("Invalid node ID parameter"))
        }
    node_path = IPathElements(node)
    if thesaurus_id not in node_path.parents:
        return {
            'status': 'error',
            '@myams.message': translate(_("This node is not a child of the current context"))
        }
    old_parent = intids.queryObject(old_parent_id) if old_parent_id else request.context
    old_parent_path = IPathElements(old_parent)
    if thesaurus_id not in old_parent_path.parents:
        return {
            'status': 'error',
            '@myams.message': translate(_("Old parent is not a child of the current context"))
        }
    if IThesaurusTerm.providedBy(old_parent) and (old_parent not in node.get_parents()):
        return {
            'status': 'error',
            '@myams.message': translate(_("Old parent is not a parent of the current node"))
        }
    new_parent = intids.queryObject(new_parent_id) if new_parent_id else request.context
    if not (IThesaurus.providedBy(new_parent) or IThesaurusTerm.providedBy(new_parent)):
        return {
            'status': 'error',
            '@myams.message': translate(_("New parent is not a site container"))
        }
    new_parent_path = IPathElements(new_parent)
    if thesaurus_id not in new_parent_path.parents:
        return {
            'status': 'error',
            '@myams.message': translate(_("New parent is not a child of the current context"))
        }
    if IThesaurusTerm.providedBy(new_parent) and (node in new_parent.get_parents()):
        return {
            'status': 'error',
            '@myams.message': translate(_("Can't reparent object to one of it's children"))
        }
    # mode child to new parent
    old_generic = node.generic
    if ((old_generic is None) or (old_generic is old_parent)) and (old_generic is not new_parent):
        node.generic = new_parent if IThesaurusTerm.providedBy(new_parent) else None
        if old_generic is not None:
            specifics = old_parent.specifics
            if node in specifics:
                specifics.remove(node)
                old_parent.specifics = specifics
        else:  # previous top term, remove it from thesaurus top terms
            top_terms = thesaurus.top_terms
            if node in top_terms:
                top_terms.remove(node)
                thesaurus.top_terms = top_terms
        if node.generic is None:
            if (node.usage is None) and (node not in thesaurus.top_terms):
                thesaurus.top_terms += [node,]
        else:
            node.generic.specifics += [node,]
    # update generic terms order
    if node.generic is None:
        terms = list(thesaurus.top_terms)
        terms.remove(node)
        terms.insert(index, node)
        thesaurus.top_terms = terms
    else:
        terms = list(node.generic.specifics)
        terms.remove(node)
        terms.insert(index, node)
        node.generic.specifics = terms
    return {
        'status': 'success'
    }


@view_config(name='switch-extension.json',
             context=IThesaurus, request_type=IPyAMSLayer,
             permission=MANAGE_THESAURUS_CONTENT_PERMISSION,
             renderer='json')
def switch_term_extension(request):
    """Term extension switcher"""
    label = request.get_param('term')
    extension_name = request.get_param('extension')
    if not (label and extension_name):
        raise HTTPBadRequest("Missing argument(s)")
    thesaurus = request.context
    term = thesaurus.terms.get(unescape(label))
    if term is None:
        raise HTTPBadRequest("Term not found")
    extension = query_utility(IThesaurusTermExtension, name=extension_name)
    if extension is None:
        raise HTTPBadRequest("Extension not found")
    term.extensions = term.extensions | {extension_name}
    # prepare tree refresh
    apply_skin(request, AdminSkin)
    return camel_dict({
        'status': 'success',
        '@myams.events': [
            get_json_table_row_refresh_event(thesaurus, request, IThesaurusTermsTreeTable, term)
        ]
    })


@view_config(name='switch-extract.json',
             context=IThesaurus, request_type=IPyAMSLayer,
             permission=VIEW_SYSTEM_PERMISSION,
             renderer='json')
def switch_term_extract(request):
    """Term extract switcher"""
    label = request.get_param('term')
    extract_name = request.get_param('extract')
    if not (label and extract_name):
        raise HTTPBadRequest("Missing argument(s)")
    thesaurus = request.context
    term = thesaurus.terms.get(unescape(label))
    if term is None:
        raise HTTPBadRequest("Term not found")
    extract = IThesaurusExtracts(thesaurus).get(extract_name)
    if extract is None:
        raise HTTPBadRequest("Extract not found")
    if not request.has_permission(MANAGE_THESAURUS_EXTRACT_PERMISSION, context=extract):
        raise HTTPForbidden("You are not authorized to update this extract")
    if extract.__name__ in (term.extracts or ()):
        extract.remove_term(term)
    else:
        extract.add_term(term)
    # prepare tree refresh
    apply_skin(request, AdminSkin)
    if term.generic is None:
        parent = term
    else:
        parent = term.get_parents()[-1]
    table = create_object(IThesaurusTermsTreeTable, context=thesaurus, request=request)
    table.update()
    events = [get_json_table_row_refresh_event(thesaurus, request, table, term)]
    if term.specifics:
        events.append({
            'type': 'datatable:tree:expand',
            'payload': {
                'table_id': get_table_id(table),
                'node_id': get_row_id(table, parent),
                'rows': get_table_rows(table, parent, term.specifics[0])
            }
        })
    return camel_dict({
        'status': 'success',
        '@myams.events': events
    })


#
# Thesaurus terms order reset
#

@ui_config(component='ui.dropdown-option',
           mappings={
               'label': FieldMapping('props.label',
                                     getter=lambda _, x, req: req.localizer.translate(x.label)
                                            if x.label else None),
               'icon_class': FieldMapping('props.icon',
                                          converter=get_icon_name),
               'href': FieldMapping({
                   'props.action.type': 'api',
                   'props.action.target': lambda attr, ctx, req: absolute_url(ctx.context, req, attr),
                   'props.action.method': 'POST',
                   'props.action.confirm.title': lambda attr, ctx, req:
                       req.localizer.translate(_("Confirm reordering")),
                   'props.action.confirm.message': lambda attr, ctx, req:
                       req.localizer.translate(_("Are you sure you want to reset the alphabetical terms order?")),
               })
           })
@viewlet_config(name='reset-terms-order.action',
                context=IThesaurus, layer=IAdminLayer, view=IThesaurusTermsTreeTable,
                manager=IContextActionsDropdownMenu, weight=10,
                permission=MANAGE_THESAURUS_CONTENT_PERMISSION)
class ThesaurusResetTermsOrderAction(MenuItem):
    """Thesaurus terms order reset action"""

    label = _("Reset terms alphabetic order")
    icon_class = 'fas fa-list-ol'

    href = 'reset-terms-order.json'
    modal_target = True


@view_config(name='reset-terms-order.json',
             context=IThesaurus,
             request_type=IPyAMSLayer, request_method='POST',
             permission=MANAGE_THESAURUS_CONTENT_PERMISSION,
             renderer='json')
def reset_thesaurus_terms_order(request):
    """Reset thesaurus terms alphabetical order"""
    thesaurus = request.context
    translate = request.localizer.translate
    progress_id = f'thesaurus::reorder::{get_progress_id()}'
    init_progress_status(progress_id,
                         owner=request.principal.title,
                         label=translate(_("Thesaurus '{thesaurus}'")).format(
                                 thesaurus=thesaurus.title),
                         length=len(thesaurus.terms))
    scheduler = get_utility(IScheduler)
    intids = get_utility(IIntIds)
    task = create_object(IThesaurusReorderTask,
                         thesaurus_id=intids.queryId(thesaurus),
                         principal_id=request.principal.id,
                         progress_id=progress_id,
                         base_url=request.application_url)
    task.name = translate(_("Thesaurus '{thesaurus}' terms reordering")).format(thesaurus=thesaurus.title)
    scheduler[progress_id] = task
    task.launch()
    return camel_dict({
        'status': 'success',
        '@myams.events': [{
            'type': 'progress:track',
            'payload': {
                'progress_id': progress_id
            }
        }]
    })


@factory_config(IThesaurusReorderTask)
class ThesaurusReorderTask(Task):
    """Thesaurus reorder task"""

    is_zodb_task = True

    def __init__(self, thesaurus_id, principal_id, progress_id, base_url):
        super().__init__()
        self.thesaurus_id = thesaurus_id
        self.principal_id = principal_id
        self.progress_id = progress_id
        self.base_url = base_url

    def run(self, report, **kwargs):
        """Task run method"""
        intids = get_utility(IIntIds)
        thesaurus = intids.queryObject(self.thesaurus_id)
        request = check_request(principal_id=self.principal_id,
                                base_url=self.base_url)
        translate = request.localizer.translate
        try:
            length = len(thesaurus.terms)
            for index, term in enumerate(thesaurus.terms.values()):
                if self.progress_id and (not index % 1000):
                    set_progress_status(self.progress_id, RUNNING_PROGRESS_STATUS,
                                        message=translate(_("Reordering terms...")),
                                        length=length,
                                        current=index)
                if term.specifics:
                    term.specifics = sorted(term.specifics, key=lambda t: t.label)
                try:
                    if not index % 20000:
                        ITransactionManager(thesaurus).commit()
                    elif not index % 1000:
                        ITransactionManager(thesaurus).savepoint()
                except:
                    pass
        finally:
            if self.__parent__ is not None:
                del self.__parent__[self.__name__]
            apply_skin(request, AdminSkin)
            set_progress_status(self.progress_id, FINISHED_PROGRESS_STATUS,
                                events=[
                                    get_json_table_refresh_event(thesaurus, request, IThesaurusTermsTreeTable)
                                ])
        return TASK_STATUS_OK, None
