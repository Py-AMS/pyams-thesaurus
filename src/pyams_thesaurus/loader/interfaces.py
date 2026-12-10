# All Rights Reserved.
#
# This software is subject to the provisions of the Zope Public License,
# Version 2.1 (ZPL).  A copy of the ZPL should accompany this distribution.
# THIS SOFTWARE IS PROVIDED "AS IS" AND ANY AND ALL EXPRESS OR IMPLIED
# WARRANTIES ARE DISCLAIMED, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
# WARRANTIES OF TITLE, MERCHANTABILITY, AGAINST INFRINGEMENT, AND FITNESS
# FOR A PARTICULAR PURPOSE.
#

__docformat__ = 'restructuredtext'

from pyams_thesaurus.interfaces.loader import IThesaurusExporterHandler, IThesaurusLoaderHandler


class ISKOSThesaurusLoaderHandler(IThesaurusLoaderHandler):
    """SKOS thesaurus loader handler interface"""


class ISKOSThesaurusExporterHandler(IThesaurusExporterHandler):
    """SKOS thesaurus exporter handler interface"""


class ISuperdocThesaurusLoaderHandler(IThesaurusLoaderHandler):
    """Superdoc thesaurus loader handler interface"""


class ISuperdocThesaurusExporterHandler(IThesaurusExporterHandler):
    """Superdoc thesaurus exporter handler interface"""


class ITaxrefThesaurusLoaderHandler(IThesaurusLoaderHandler):
    """Taxref thesaurus loader handler interface"""
