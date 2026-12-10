Changelog
=========

3.0.2
-----
 - corrected imbricated f-strings for Python <= 3.11
 - imports cleanup

3.0.1
-----
 - corrected imbricated f-strings for Python <= 3.11

3.0.0
-----
 - updated Python support for versions 3.9 to 3.11
 - migrated to PyAMS v3

2.3.2
-----
 - use unique ID instead of name to define thesaurus extract key to avoid errors when using special
   characters in names

2.3.1
-----
 - updated thesaurus breadcrumb label

2.3.0
-----
 - added french National Museum of Natural History (MNHN) TaxREF format loader

2.2.0
-----
 - added helper to update term label without changing it's internal ID
 - added support for Python 3.12

2.1.4
-----
 - updated lxml parser configuration to avoid XXE vulnerability
 - updated extract terms tree widget template

2.1.3
-----
 - added public label property to thesaurus terms

2.1.2
-----
 - updated terms tree module resources
 - updated CSS
 - updated Gulp task names

2.1.1
-----
 - updated doctests

2.1.0
-----
 - updated thesaurus extracts interface

2.0.2
-----
 - updated REST API route name and path configuration setting name

2.0.1
-----
 - updated modal forms title

2.0.0
-----
 - migrated to Pyramid 2.0

1.3.5
-----
 - updated API usage permission
 - updated context actions viewlet manager name
 - added thesaurus names title factory

1.3.4
-----
 - updated Colander API schemas for better OpenAPI specifications

1.3.3
-----
 - version mismatch

1.3.2
-----
 - added check for undefined thesaurus name in terms selection widget
 - added support for Python 3.11

1.3.1
-----
 - added missing IAttributeAnnotatable base interface to terms

1.3.0
-----
 - added thesaurus method to remove terms
 - small updates in management interface

1.2.2
-----
 - added CORS validators and OPTIONS handler to REST services

1.2.1
-----
 - updated internal properties of thesaurus widget base class
 - updated thesaurus terms tree widget template
 - PyAMS_security interfaces refactoring
 - added support for Python 3.10

1.2.0
-----
 - added REST API to get thesaurus extracts
 - updated thesaurus vocabularies
 - updated thesaurus terms tree widget template

1.1.1
-----
 - updated terms election widget CSS classes and styles

1.1.0
-----
 - added thesaurus index type
 - updated MyAMS module registration
 - use new context base add action

1.0.3
-----
 - updated thesaurus manager attribute name used to display menu in ZMI home page

1.0.2.1
-------
 - updated release tag

1.0.2
-----
 - updated package description
 - JS code cleanup

1.0.1
-----
 - initialize NLTK library in doctests

1.0.0
-----
 - initial release
