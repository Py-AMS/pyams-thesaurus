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

"""PyAMS_thesaurus.zmi.interfaces module

This module defines thesaurus management components interfaces.
"""

from zope.interface import Interface
from zope.schema import TextLine

from pyams_skin.interfaces.widget import IDynamicSelectWidget

__docformat__ = 'restructuredtext'

from pyams_table.interfaces import ITable


class IThesaurusTermsTreeMenu(Interface):
    """Thesaurus terms tree menu marker interface"""


class IThesaurusTermWidget(IDynamicSelectWidget):
    """Single term widget"""

    thesaurus_name = TextLine(title="Thesaurus name",
                              required=False)

    extract_name = TextLine(title="Extract name",
                            required=False)


class IThesaurusTermsListWidget(IDynamicSelectWidget):
    """Terms list widget"""

    thesaurus_name = TextLine(title="Thesaurus name",
                              required=False,
                              default='')

    extract_name = TextLine(title="Extract name",
                            required=False,
                            default='')


class IThesaurusTermsTreeWidget(IThesaurusTermsListWidget):
    """Terms tree widget"""


class IThesaurusListTable(ITable):
    """Thesaurus list table marker interface"""


class IThesaurusListView(Interface):
    """Thesaurus list view marker interface"""


class IThesaurusContentView(Interface):
    """Thesaurus content view marker interface"""


class IThesaurusTermsTreeTable(ITable):
    """Thesaurus terms tree table marker interface"""
    
    
class IThesaurusTermsTreeView(Interface):
    """Thesaurus terms tree view marker interface"""


class IThesaurusExtractsTable(ITable):
    """Thesaurus extracts table marker interface"""


class IThesaurusExtractsView(Interface):
    """Thesaurus extracts view marker interface"""
