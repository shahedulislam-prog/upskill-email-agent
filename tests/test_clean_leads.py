import unittest
import pandas as pd

from scripts.clean_leads import clean_dataframe


class TestCleanLeads(unittest.TestCase):
    def test_filters_chains_placeholders_and_deduplicates(self):
        df = pd.DataFrame([
            {"Name": "Winners", "Address": "Toronto ON", "Website": "https://winners.ca", "Emails": "first}_{last}@winners.ca,jane_doe@winners.ca"},
            {"Name": "Cocktail Emporium", "Address": "65 Front St W, Toronto ON M5J 1E6", "Website": "https://cocktailemporium.com", "Emails": "info@cocktailemporium.com,kristen@cocktailemporium.com"},
            {"Name": "Cocktail Emporium", "Address": "972 Queen St W, Toronto ON M6J 1H1", "Website": "https://cocktailemporium.com", "Emails": "info@cocktailemporium.com,kristen@cocktailemporium.com"},
            {"Name": "Canadian Naturalist", "Address": "220 Yonge St, Toronto ON M5B 2H1", "Website": "https://cadillacfairview.com", "Emails": "cfconnect@cadillacfairview.com,hello@canadiannaturalist.ca"},
        ])
        cleaned, rejected = clean_dataframe(df)
        self.assertEqual(len(cleaned), 2)
        emails = {r["email"] for r in cleaned}
        self.assertEqual(emails, {"kristen@cocktailemporium.com", "hello@canadiannaturalist.ca"})
        self.assertGreaterEqual(len(rejected), 4)


if __name__ == "__main__":
    unittest.main()
