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

"""PyAMS_thesaurus.loader main module

This module defines common thesaurus loaders components and base classes.
"""

import os
from datetime import datetime
from tempfile import TemporaryFile

from zope.componentvocabulary.vocabulary import UtilityVocabulary
from zope.interface import alsoProvides, implementer, noLongerProvides
from zope.schema.fieldproperty import FieldProperty

from pyams_scheduler.interfaces.task import TASK_STATUS_OK
from pyams_scheduler.task import Task
from pyams_thesaurus.interfaces.loader import IThesaurusExporter, IThesaurusExporterHandler, \
    IThesaurusLoader, IThesaurusLoaderHandler, IThesaurusLoaderTask, IThesaurusUpdaterConfiguration, \
    THESAURUS_EXPORTERS_VOCABULARY, THESAURUS_LOADERS_VOCABULARY
from pyams_thesaurus.interfaces.term import IThesaurusLoaderTerm, IThesaurusTerm, IThesaurusTermsContainer
from pyams_thesaurus.interfaces.thesaurus import IThesaurus, IThesaurusDescription
from pyams_utils.factory import create_object, factory_config
from pyams_utils.interfaces.progress import FINISHED_PROGRESS_STATUS, RUNNING_PROGRESS_STATUS
from pyams_utils.progress import set_progress_status
from pyams_utils.registry import get_utility
from pyams_utils.request import check_request, query_request
from pyams_utils.unicode import translate_string
from pyams_utils.vocabulary import vocabulary_config

__docformat__ = 'restructuredtext'

from pyams_thesaurus import _


#
# Thesaurus loader classes
#

@factory_config(IThesaurusDescription)
class ThesaurusLoaderDescription:
    """Thesaurus loader description"""

    title = FieldProperty(IThesaurusDescription['title'])
    subject = FieldProperty(IThesaurusDescription['subject'])
    description = FieldProperty(IThesaurusDescription['description'])
    language = FieldProperty(IThesaurusDescription['language'])
    creator = FieldProperty(IThesaurusDescription['creator'])
    publisher = FieldProperty(IThesaurusDescription['publisher'])
    _created = FieldProperty(IThesaurusDescription['created'])

    @property
    def created(self):
        """Creation date getter"""
        return self._created

    @created.setter
    def created(self, value):
        """Creation date setter"""
        if isinstance(value, str):
            try:
                value = datetime.strptime(value, '%Y-%m-%d').date()
            except ValueError:
                value = datetime.today().date()
        self._created = value


@factory_config(IThesaurusLoaderTerm)
class ThesaurusLoaderTerm:  # pylint: disable=too-many-instance-attributes
    """Thesaurus loader term"""

    def __init__(self, label, alt=None, definition=None, note=None,  # pylint: disable=too-many-arguments
                 generic=None, specifics=None, associations=None,
                 usage=None, used_for=None, created=None, modified=None,
                 weight=0, properties=None):
        self.label = label
        self.alt = alt
        self.definition = definition
        self.note = note
        self.generic = generic
        self.specifics = specifics or []
        self.associations = associations or []
        self.usage = usage
        self.used_for = used_for or []
        self.created = created
        self.modified = modified
        self.weight = int(weight)
        self.properties = properties or {}


@implementer(IThesaurusLoaderHandler)
class BaseThesaurusLoaderHandler:
    """Base thesaurus loader handler"""

    def __init__(self, configuration):
        self.configuration = configuration


class XMLThesaurusLoaderHandler(BaseThesaurusLoaderHandler):
    """Base XML thesaurus loader handler"""


@implementer(IThesaurusLoader)
class BaseThesaurusLoader:
    """Base thesaurus loader"""

    handler = None

    def load(self, data, configuration=None, progress_id=None):  # pylint: disable=too-many-locals,too-many-branches,too-many-statements
        """Terms loader"""
        handler = create_object(self.handler,
                                configuration=configuration)  # pylint: disable=not-callable
        if isinstance(data, tuple):
            data = data[1]
        if hasattr(data, 'seek'):
            data.seek(0)
        # raw terms loading
        if progress_id:
            set_progress_status(progress_id, RUNNING_PROGRESS_STATUS,
                                message="Loading: reading input file...")
        description, terms = handler.read(data, configuration, progress_id)
        if configuration and configuration.language and not description.language:
            description.language = configuration.language
        request = check_request()
        translate = request.localizer.translate
        store = create_object(IThesaurusTermsContainer)
        # first loop to initialize terms
        length = len(terms)
        for index, (key, term) in enumerate(terms.items()):
            if progress_id and not (index % 1000):
                set_progress_status(progress_id, RUNNING_PROGRESS_STATUS,
                                    message=translate(_("Creating new thesaurus terms...")),
                                    length=length,
                                    current=index)
            new_term = create_object(IThesaurusTerm,
                                     label=term.label,
                                     alt=term.alt,
                                     definition=term.definition,
                                     note=term.note,
                                     created=term.created,
                                     modified=term.modified)
            alsoProvides(new_term, IThesaurusLoaderTerm)
            store[key] = new_term
            noLongerProvides(new_term, IThesaurusLoaderTerm)
        # second loop to update terms links
        length = len(terms)
        for index, (key, term) in enumerate(terms.items()):
            if progress_id and not (index % 1000):
                set_progress_status(progress_id, RUNNING_PROGRESS_STATUS,
                                    message=translate(_("Updating thesaurus terms associations...")),
                                    length=length,
                                    current=index)
            # check generic term
            store_term = store.get(key)
            if term.generic:
                target = store.get(term.generic)
                if target is not None:
                    store_term.generic = target
                    target.specifics = list(set(target.specifics) | {store_term})
            # check specific terms
            if term.specifics:
                store_term.specifics = sorted(filter(bool, [
                    store.get(specific)
                    for specific in term.specifics
                ]), key=lambda x: x.label)
                for subterm in store_term.specifics:
                    subterm.generic = store_term
            # check associations
            if term.associations:
                store_term.associations = list(filter(bool, [
                    store.get(association)
                    for association in term.associations
                ]))
            # check usage term
            if term.usage:
                terms_target = terms.get(term.usage)
                if terms_target is not None:
                    store_target = store.get(term.usage)
                    if store_target is not None:
                        store_term.usage = store_target
                        store_target.used_for = set(store_target.used_for or ()) | {store_term}
        return create_object(IThesaurus,
                             description=description,
                             terms=store,
                             reset_terms=False)


@vocabulary_config(name=THESAURUS_LOADERS_VOCABULARY)
class ThesaurusLoadersVocabulary(UtilityVocabulary):
    """Thesaurus loaders vocabulary"""

    interface = IThesaurusLoader
    nameOnly = True


@factory_config(IThesaurusLoaderTask)
class ThesaurusLoaderTask(Task):
    """Thesaurus loader task"""

    is_zodb_task = True

    def __init__(self, thesaurus, configuration, progress_id):
        super().__init__()
        self.thesaurus = thesaurus
        self.configuration = configuration
        self.progress_id = progress_id

    def run(self, report, **kwargs):
        """Task run method"""
        set_progress_status(self.progress_id, RUNNING_PROGRESS_STATUS)
        datafile = self.configuration.get('data')
        if datafile:
            try:
                thesaurus = self.thesaurus
                with open(datafile, 'rb') as data:
                    self.configuration['data'] = (datafile, data)
                    configuration = create_object(IThesaurusUpdaterConfiguration, **self.configuration)
                    loader = get_utility(IThesaurusLoader, name=configuration.format)
                    source = loader.load(data, configuration, self.progress_id)
                    thesaurus.merge(configuration, source, self.progress_id,
                                    clear=configuration.clear)
            finally:
                self.configuration = None
                if self.__parent__ is not None:
                    del self.__parent__[self.__name__]
                if os.path.exists(datafile):
                    os.unlink(datafile)
                set_progress_status(self.progress_id, FINISHED_PROGRESS_STATUS)
        return TASK_STATUS_OK, None


#
# Thesaurus exporters classes
#

@implementer(IThesaurusExporterHandler)
class BaseThesaurusExporterHandler:
    """Base thesaurus exporter handler"""

    content_type = None

    def __init__(self, configuration):
        self.configuration = configuration


class XMLThesaurusExporterHandler(BaseThesaurusExporterHandler):
    """Base XML thesaurus exporter handler"""

    content_type = 'text/xml'

    def _write(self, thesaurus, configuration=None):
        """Thesaurus exporter internal write method"""
        raise NotImplementedError

    def write(self, thesaurus, output, configuration=None):
        """Thesaurus exporter write method"""
        doc = self._write(thesaurus, configuration)
        doc.write(output, encoding='utf-8', xml_declaration=True,
                  standalone=True, pretty_print=True)
        return {'Content-Type': 'text/xml; encoding=utf-8'}


@implementer(IThesaurusExporter)
class BaseThesaurusExporter:
    """Base thesaurus exporter"""

    handler = None

    def export(self, thesaurus, configuration=None):
        """Thesaurus export"""
        handler = create_object(self.handler,
                                configuration=configuration)  # pylint: disable=not-callable
        output = TemporaryFile()
        result = handler.write(thesaurus, output, configuration)
        request = query_request()
        if request is not None:
            filename = translate_string(configuration.filename or (thesaurus.name + '.xml'),
                                        escape_slashes=True, force_lower=False, spaces='-')
            request.response.headers.extend({
                'Content-Type': result.get('Content-Type', 'text/plain'),
                'Content-Disposition': 'attachment; filename="{0}"'.format(filename)
            })
        return output


@vocabulary_config(name=THESAURUS_EXPORTERS_VOCABULARY)
class ThesaurusExportersVocabulary(UtilityVocabulary):
    """Thesaurus exporters vocabulary"""

    interface = IThesaurusExporter
    nameOnly = True
