# Example: google_local_services search engine
import pytest
import os
import serpapi

@pytest.mark.live
def test_search_google_local_services(client):

  data = client.search({
      'engine': 'google_local_services',
      'q': 'electrician',
      'data_cid': '6745062158417646970',
  })
  assert data['search_metadata']['status'] == 'Success'
  ads = data.get('local_ads', [])
  assert isinstance(ads, list)
  if data.get('search_information', {}).get('local_ads_state') == 'Fully empty':
    assert not ads
    assert data.get('error') == "Google Local Services hasn't returned any results for this query."
  else:
    assert data.get('error') is None
    assert ads
