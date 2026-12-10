# All Rights Reserved.
#
# This software is subject to the provisions of the Zope Public License,
# Version 2.1 (ZPL).  A copy of the ZPL should accompany this distribution.
# THIS SOFTWARE IS PROVIDED "AS IS" AND ANY AND ALL EXPRESS OR IMPLIED
# WARRANTIES ARE DISCLAIMED, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
# WARRANTIES OF TITLE, MERCHANTABILITY, AGAINST INFRINGEMENT, AND FITNESS
# FOR A PARTICULAR PURPOSE.
#

import codecs
import csv
import io

import chardet

from pyams_thesaurus.interfaces.loader import IThesaurusLoader
from pyams_thesaurus.interfaces.term import IThesaurusLoaderTerm
from pyams_thesaurus.interfaces.thesaurus import IThesaurusDescription
from pyams_thesaurus.loader import BaseThesaurusLoader, BaseThesaurusLoaderHandler
from pyams_thesaurus.loader.interfaces import ITaxrefThesaurusLoaderHandler
from pyams_utils.factory import create_object, factory_config
from pyams_utils.interfaces.progress import RUNNING_PROGRESS_STATUS
from pyams_utils.progress import set_progress_status
from pyams_utils.registry import utility_config
from pyams_utils.request import check_request

__docformat__ = 'restructuredtext'

from pyams_thesaurus import _


@factory_config(ITaxrefThesaurusLoaderHandler)
class TaxrefThesaurusLoaderHandler(BaseThesaurusLoaderHandler):
    """TaxRef thesaurus loader handler"""

    def read(self, data, configuration=None, progress_id=None):
        """TaxRef file loader reader"""
        if configuration is None:
            configuration = self.configuration
        encoding = None
        if configuration and configuration.encoding:
            encoding = configuration.encoding
        if (not encoding) and isinstance(data, str):
            encoding = chardet.detect(data[:1000]).get('encoding', 'utf-8')
        # define description
        description = create_object(IThesaurusDescription)
        if configuration and configuration.language:
            description.language = configuration.language
        # load terms
        if encoding !=  'utf-8':
            data = io.StringIO(codecs.getreader(encoding).decodeLocation(data.read())[0].encode('utf-8'))
        utf_reader = codecs.getreader('utf-8')
        # first pass: load elements
        request = check_request()
        translate = request.localizer.translate
        terms = {}
        csv_reader = csv.DictReader(utf_reader(data), delimiter=';', quotechar='"')
        for index, row in enumerate(csv_reader):
            if progress_id and not (index % 1000):
                set_progress_status(progress_id, RUNNING_PROGRESS_STATUS,
                                    message=translate(_("Loading CSV: reading input file...")),
                                    current=index)
            cd_nom = row.get('CD_NOM')
            if not cd_nom:
                continue
            lb_nom = row.get('LB_NOM')
            lb_auteur = row.get('LB_AUTEUR')
            cd_ref = row.get('CD_REF')
            cd_sup = row.get('CD_TAXSUP')
            url = row.get('URL')
            if configuration.import_synonyms:
                names = list(filter(bool,
                                         map(str.strip,
                                             row.get('NOM_VERN', '').split(','))))
            else:
                names = None
            terms[cd_nom] = create_object(IThesaurusLoaderTerm,
                                          label=lb_nom,
                                          note=lb_auteur,
                                          definition=url,
                                          generic=cd_sup,
                                          usage=cd_ref if cd_ref != cd_nom else None,
                                          used_for=names)
            for name in names or ():
                if name not in terms:
                    terms[name] = create_object(IThesaurusLoaderTerm,
                                                label=name,
                                                usage=cd_nom)
        return description, terms


@utility_config(name='TaxRef',
                provides=IThesaurusLoader)
class TaxrefThesaurusLoader(BaseThesaurusLoader):
    """TaxRef format thesaurus loader"""

    handler = ITaxrefThesaurusLoaderHandler
