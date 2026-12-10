# All Rights Reserved.
#
# This software is subject to the provisions of the Zope Public License,
# Version 2.1 (ZPL).  A copy of the ZPL should accompany this distribution.
# THIS SOFTWARE IS PROVIDED "AS IS" AND ANY AND ALL EXPRESS OR IMPLIED
# WARRANTIES ARE DISCLAIMED, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
# WARRANTIES OF TITLE, MERCHANTABILITY, AGAINST INFRINGEMENT, AND FITNESS
# FOR A PARTICULAR PURPOSE.
#

from datetime import datetime, timezone

from pyramid.httpexceptions import HTTPBadRequest
from pyramid.interfaces import IRequest
from pyramid.response import Response

from zope.interface import Interface, implementer

from pyams_auth_stoken.interfaces import ISecuredTokenView
from pyams_form.ajax import ajax_form_config
from pyams_form.button import Buttons, handler
from pyams_form.field import Fields
from pyams_form.interfaces.form import IAJAXFormRenderer
from pyams_layer.interfaces import IPyAMSLayer
from pyams_pagelet.pagelet import pagelet_config
from pyams_scheduler.interfaces import IScheduler
from pyams_scheduler.interfaces.task import IDateTaskScheduling, SCHEDULER_TASK_DATE_MODE
from pyams_scheduler.process import TaskRunnerThread

from pyams_skin.schema.button import CloseButton, SubmitButton
from pyams_skin.viewlet.menu import MenuItem
from pyams_thesaurus.interfaces import MANAGE_THESAURUS_CONTENT_PERMISSION
from pyams_thesaurus.interfaces.loader import IThesaurusExporter, IThesaurusExporterConfiguration, IThesaurusLoaderTask, \
    IThesaurusUpdaterConfiguration
from pyams_thesaurus.interfaces.thesaurus import IThesaurus
from pyams_thesaurus.zmi.interfaces import IThesaurusTermsTreeTable
from pyams_utils.adapter import ContextRequestViewAdapter, adapter_config
from pyams_utils.dict import camel_dict
from pyams_utils.factory import create_object
from pyams_utils.interfaces import IJSONConverter
from pyams_utils.progress import get_progress_id, init_progress_status
from pyams_utils.registry import get_utility, query_utility
from pyams_utils.timezone import tztime
from pyams_utils.url import absolute_url
from pyams_viewlet.viewlet import viewlet_config
from pyams_zmi.form import AdminModalAddForm
from pyams_zmi.interfaces import IAdminLayer
from pyams_zmi.interfaces.viewlet import IContextActionsDropdownMenu

__docformat__ = 'restructuredtext'

from pyams_thesaurus import _


#
# Thesaurus import components
#

@viewlet_config(name='import-terms.action',
                context=IThesaurus, layer=IAdminLayer, view=IThesaurusTermsTreeTable,
                manager=IContextActionsDropdownMenu, weight=20,
                permission=MANAGE_THESAURUS_CONTENT_PERMISSION)
class ThesaurusImportAction(MenuItem):
    """Thesaurus import action"""

    label = _("Import terms")
    icon_class = 'fas fa-upload'

    href = 'import-terms.html'
    modal_target = True


class IThesaurusImportFormButtons(Interface):
    """Thesaurus import form buttons interface"""

    add = SubmitButton(name='add',
                       title=_("Import terms"))

    close = CloseButton(name='close',
                        title=_("Cancel"))


@ajax_form_config(name='import-terms.html',
                  context=IThesaurus, layer=IPyAMSLayer,
                  permission=MANAGE_THESAURUS_CONTENT_PERMISSION)
class ThesaurusImportForm(AdminModalAddForm):
    """Thesaurus import form"""

    subtitle = _("Import new terms")
    legend = _("Terms import settings")

    fields = Fields(IThesaurusUpdaterConfiguration).select('clear', 'conflict_suffix', 'data',
                                                           'format', 'import_synonyms',
                                                           'language', 'encoding')
    buttons = Buttons(IThesaurusImportFormButtons)

    progress_id = None

    def update_widgets(self, prefix=None):
        super().update_widgets(prefix)
        language = self.widgets.get('language')
        if language is not None:
            language.no_value_message = _("-- automatic detection -- (if available)")
        encoding = self.widgets.get('encoding')
        if encoding is not None:
            encoding.no_value_message = _("-- automatic detection -- (if available)")

    @handler(IThesaurusImportFormButtons['add'])
    def handle_import(self, action):
        """Import action handler"""
        super().handle_add(self, action)  # pylint: disable=too-many-function-args

    def create(self, data):
        self.progress_id = f'thesaurus::loader::{get_progress_id()}'
        init_progress_status(self.progress_id,
                             owner=self.request.principal.title,
                             label=self.request.localizer.translate(_("Thesaurus '{thesaurus}'")).format(
                                     thesaurus=self.context.title))
        return create_object(IThesaurusUpdaterConfiguration)

    def add(self, obj):  # pylint: disable=arguments-renamed
        scheduler = get_utility(IScheduler)
        task = create_object(IThesaurusLoaderTask,
                             thesaurus=self.context,
                             configuration=IJSONConverter(obj).to_json(),
                             progress_id=self.progress_id)
        task.schedule_mode = SCHEDULER_TASK_DATE_MODE
        task_schedule = IDateTaskScheduling(task)
        task_schedule.start_date = tztime(datetime.now(timezone.utc))
        task_schedule.active = True
        scheduler[self.progress_id] = task
        # Don't use classic "task.launch()" here, because imported data file must be located on the
        # server which received the initial request; using "task.launch()" could execute the task on
        # another server running the scheduler, which would not have access to the uploaded file
        TaskRunnerThread(scheduler, task).start()


@adapter_config(required=(IThesaurus, IAdminLayer, ThesaurusImportForm),
                provides=IAJAXFormRenderer)
class ThesaurusImportFormRenderer(ContextRequestViewAdapter):
    """Thesaurus import form renderer"""

    def render(self, changes):  # pylint: disable=no-self-use
        """AJAX form renderer"""
        if changes is None:
            return None
        return camel_dict({
            'status': 'success',
            '@myams.events': [{
                'type': 'progress:track',
                'payload': {
                    'progress_id': self.view.progress_id
                }
            }]
        })


#
# Thesaurus export components
#

@viewlet_config(name='export-terms.action',
                context=IThesaurus, layer=IAdminLayer, view=IThesaurusTermsTreeTable,
                manager=IContextActionsDropdownMenu, weight=30,
                permission=MANAGE_THESAURUS_CONTENT_PERMISSION)
class ThesaurusExportAction(MenuItem):
    """Thesaurus export action"""

    label = _("Export terms")
    icon_class = 'fas fa-download'

    href = 'export-terms.html'
    modal_target = True


class IThesaurusExportFormButtons(Interface):
    """Thesaurus export form buttons interface"""

    export = SubmitButton(name='export',
                          title=_("terms-export-button", default="Export terms"))

    close = CloseButton(name='close',
                        title=_("Cancel"))


@ajax_form_config(name='export-terms.html',  # pylint: disable=abstract-method
                  context=IThesaurus, layer=IPyAMSLayer,
                  permission=MANAGE_THESAURUS_CONTENT_PERMISSION,
                  ajax_xhr=False, ajax_require_csrf=False)
class ThesaurusExportForm(AdminModalAddForm):
    """Thesaurus export form"""

    subtitle = _("terms-export-title", default="Export terms")
    legend = _("Terms export settings")

    fields = Fields(IThesaurusExporterConfiguration)
    buttons = Buttons(IThesaurusExportFormButtons)

    object_data = {
        'ams-form-download-target': 'thesaurus-export-frame'
    }

    exporter = None

    @handler(IThesaurusExportFormButtons['export'])
    def handle_export(self, action):
        """Export action handler"""
        super().handle_add(self, action)  # pylint: disable=too-many-function-args

    def create_and_add(self, data):
        data = data.get(self, {})
        return create_object(IThesaurusExporterConfiguration, **data)


@adapter_config(required=(IThesaurus, IAdminLayer, ThesaurusExportForm),
                provides=IAJAXFormRenderer)
class ThesaurusExportFormRenderer(ContextRequestViewAdapter):
    """Thesaurus export form renderer"""

    def render(self, changes):
        """AJAX form renderer"""
        if changes is None:
            return None
        config = changes
        return camel_dict({
            'status': 'success',
            '@myams.events': [{
                'type': 'file:download',
                'payload': {
                    'signed_url_endpoint': absolute_url(self.context, self.request, 'export-terms.data/get-secured-token.json', query={
                        'exporter': config.format,
                        'extract': config.extract
                    }),
                    'file_name': config.filename
                }
            }]
        })


@pagelet_config(name='export-terms.data',
                context=IThesaurus, request_type=IPyAMSLayer,
                permission=MANAGE_THESAURUS_CONTENT_PERMISSION)
@implementer(ISecuredTokenView)
class ThesaurusExportDataView:
    """Thesaurus export data view"""

    secure_token_salt = 'pyams_thesaurus.export-terms'
    secured_token_max_age = 120
    secured_token_single_use = True

    def __init__(self, context, request=None):
        if IRequest.providedBy(context):
            request = context
            context = request.context
        self.context = context
        self.request = request

    def __call__(self):
        """Data view export"""
        request = self.request
        exporter = query_utility(IThesaurusExporter, name=request.get_param('exporter'))
        if exporter is None:
            raise HTTPBadRequest("Missing exporter")
        exporter_config = create_object(IThesaurusExporterConfiguration,
                                        filename=request.get_param('filename'),
                                        format=request.get_param('exporter'),
                                        extract=request.get_param('extract'))
        target = exporter.export(self.context, exporter_config)
        target.seek(0)
        headers = {
            'Content-Disposition': 'attachment',
            'Content-Type': exporter.handler.content_type
        }
        response = Response(headers=headers)
        response.body_file = target
        return response
