from .acl_anthology import ACLAnthologyScraper


class EACLScraper(ACLAnthologyScraper):
    NAME = "EACL"

    def __init__(self):
        super().__init__('eacl')
