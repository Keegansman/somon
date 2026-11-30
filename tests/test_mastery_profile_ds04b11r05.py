import unittest
from html.parser import HTMLParser
from pathlib import Path

class Structure(HTMLParser):
    void={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr','use','path','circle','polygon','polyline'}
    def __init__(self):super().__init__();self.stack=[];self.found={}
    def handle_starttag(self,tag,attrs):
        props=dict(attrs);identifier=props.get('id')
        if identifier:self.found.setdefault(identifier,[]).append((tag,dict(props),list(self.stack)))
        if tag not in self.void:self.stack.append((tag,props))
    def handle_startendtag(self,tag,attrs):self.handle_starttag(tag,attrs);self.handle_endtag(tag)
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:self.stack=self.stack[:i];break

class ProfileExplorerTests(unittest.TestCase):
    def test_dialog_shared_and_profile_entry(self):
        html=(Path(__file__).resolve().parents[1]/'web/index.html').read_text(encoding='utf8')
        doc=Structure();doc.feed(html)
        self.assertEqual(len(doc.found['mastery-explorer']),1)
        ancestors=doc.found['mastery-explorer'][0][2]
        self.assertFalse(any(props.get('id') in ('home-real','home-preview','view-home','view-riot-profile') for _,props in ancestors))
        button=doc.found['riot-mastery-open'][0]
        self.assertTrue(any(props.get('id')=='view-riot-profile' for _,props in button[2]))
        self.assertIn('home-mastery-open',doc.found)
        self.assertIn('mastery-tab-map',doc.found);self.assertIn('mastery-tab-list',doc.found)

if __name__=='__main__':unittest.main()
