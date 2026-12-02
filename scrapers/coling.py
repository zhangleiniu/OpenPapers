from .acl_anthology import ACLAnthologyScraper


class COLINGScraper(ACLAnthologyScraper):
    NAME = "COLING"

    def __init__(self):
        super().__init__('coling')
