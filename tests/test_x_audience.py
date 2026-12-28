import unittest
from datetime import datetime, timezone
from x_growth.audience import classify, summarize, collect

class AudienceTests(unittest.TestCase):
    def test_locations(self):
        cases={
            "New York, NY":("United States","NY","Eastern","New York City"),
            "Phoenix, AZ":("United States","AZ","Arizona","Phoenix"),
            "Austin TX":("United States","TX","Central","Austin"),
            "El Paso, Texas":("United States","TX","Mountain","El Paso"),
            "Texas":("United States","TX",None,None),
            "Portland":(None,)*4,
            "Portland, ME":("United States","ME","Eastern","Portland"),
            "Toronto, Canada":("Canada",None,None,None),
            "USA":("United States",None,None,None),
            "":(None,)*4,
            "LA":(None,)*4,
            "Chicago, CA":(None,)*4,
            "Georgia":(None,)*4,
            "Boston, MA / Phoenix, AZ":(None,)*4,
        }
        for location, expected in cases.items():
            self.assertEqual(classify(location),expected,location)
    def test_totals_hide_small_metros(self):
        d=summarize([{"location":"Chicago"}]*3+[{"location":"Boston"}]+[{"location":""}])
        self.assertEqual(d["countries"],{"United States":4,"Unknown":1})
        self.assertEqual(d["timezones"],{"Central":3,"Eastern":1})
        self.assertEqual(d["metros"],{"Chicago":3})
        self.assertEqual(d["blank_locations"],1)
    def test_capped_pagination(self):
        class Stub:
            mode="oauth1"
            def get(self,path,args):
                if path=="users/me":
                    return {"data":{"id":"1","username":"btbanalytics1","public_metrics":{"followers_count":50}}}
                assert args["max_results"]==2
                return {"data":[{"id":"2","location":"Boston"},{"id":"3","location":"Chicago"}],"meta":{"next_token":"next"}}
        result=collect(Stub(),2,datetime.now(timezone.utc))
        self.assertEqual(result["reads"],2)
        self.assertFalse(result["complete"])
        self.assertEqual(result["scanned"],2)
        self.assertNotIn("data",result)
if __name__=="__main__": unittest.main()
