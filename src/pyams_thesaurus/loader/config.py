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

"""PyAMS_thesaurus.loader.config module

"""

from tempfile import mkstemp

from zope.schema.fieldproperty import FieldProperty

from pyams_thesaurus.interfaces.loader import IThesaurusExporterConfiguration, \
    IThesaurusLoaderConfiguration, IThesaurusUpdaterConfiguration
from pyams_utils.adapter import ContextAdapter, adapter_config
from pyams_utils.dict import merge_dict
from pyams_utils.factory import factory_config
from pyams_utils.interfaces import IJSONConverter

__docformat__ = 'restructuredtext'


@factory_config(IThesaurusLoaderConfiguration)
class ThesaurusLoaderConfiguration:
    """Thesaurus loader configuration"""

    name = FieldProperty(IThesaurusLoaderConfiguration['name'])
    data = FieldProperty(IThesaurusLoaderConfiguration['data'])
    format = FieldProperty(IThesaurusLoaderConfiguration['format'])
    import_synonyms = FieldProperty(IThesaurusLoaderConfiguration['import_synonyms'])
    language = FieldProperty(IThesaurusLoaderConfiguration['language'])
    encoding = FieldProperty(IThesaurusLoaderConfiguration['encoding'])

    def __init__(self, **data):
        if data:
            name = data.get('name')
            if name:
                self.name = name
            self.data = data.get('data')
            self.format = data.get('format')
            self.import_synonyms = data.get('import_synonyms')
            self.language = data.get('language')
            self.encoding = data.get('encoding')


@adapter_config(required=IThesaurusLoaderConfiguration,
                provides=IJSONConverter)
class ThesaurusLoaderConfigurationJSONConverter(ContextAdapter):
    """Thesaurus loader configuration JSON converter"""

    def to_json(self):
        configuration = self.context
        data = configuration.data
        if isinstance(data, tuple):
            data = data[1]
        fd, path = mkstemp(prefix='thesaurus-loader-')
        with open(path, 'wb') as datafile:
            datafile.write(data.read())
        return {
            'name': configuration.name,
            'data': path,
            'format': configuration.format,
            'import_synonyms': configuration.import_synonyms,
            'language': configuration.language,
            'encoding': configuration.encoding
        }


@factory_config(IThesaurusUpdaterConfiguration)
class ThesaurusUpdaterConfiguration(ThesaurusLoaderConfiguration):
    """Thesaurus updater configuration"""

    clear = FieldProperty(IThesaurusUpdaterConfiguration['clear'])
    conflict_suffix = FieldProperty(IThesaurusUpdaterConfiguration['conflict_suffix'])

    def __init__(self, **data):
        super().__init__(**data)
        if data:
            self.clear = data.get('clear')
            self.conflict_suffix = data.get('conflict_suffix')


@adapter_config(required=IThesaurusUpdaterConfiguration,
                provides=IJSONConverter)
class ThesaurusUpdaterConfigurationJSONConverter(ThesaurusLoaderConfigurationJSONConverter):
    """Thesaurus updater configuration JSON converter"""

    def to_json(self):
        configuration = self.context
        return merge_dict({
            'clear': configuration.clear,
            'conflict_suffix': configuration.conflict_suffix
        }, super().to_json())


@factory_config(IThesaurusExporterConfiguration)
class ThesaurusExporterConfiguration:
    """Thesaurus exporter configuration"""

    filename = FieldProperty(IThesaurusExporterConfiguration['filename'])
    format = FieldProperty(IThesaurusExporterConfiguration['format'])
    extract = FieldProperty(IThesaurusExporterConfiguration['extract'])

    def __init__(self, **data):
        if data:
            self.filename = data.get('filename')
            self.format = data.get('format')
            self.extract = data.get('extract')


@adapter_config(required=IThesaurusExporterConfiguration,
                provides=IJSONConverter)
class ThesaurusExporterConfigurationJSONConverter(ContextAdapter):
    """Thesaurus exporter configuration JSON converter"""

    def to_json(self):
        configuration = self.context
        return {
            'filename': configuration.filename,
            'format': configuration.format,
            'extract': configuration.extract
        }
