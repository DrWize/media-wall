import tempfile
import unittest
from unittest.mock import Mock

from service.providers import MetadataEnricher, unique_tmdb_match


class PrimeArtworkTests(unittest.TestCase):
    def enricher(self, directory, results=None):
        session = Mock()

        def get(url, **kwargs):
            response = Mock()
            if '/search/tv' in url:
                query = kwargs['params']['query']
                response.json.return_value = {'results': results if results is not None else [
                    {'id': 76479, 'name': query, 'first_air_date': '2019-07-26'}]}
            else:
                response.json.return_value = {'poster_path': '/poster.jpg',
                                             'first_air_date': '2019-07-26', 'genres': []}
            return response

        session.get.side_effect = get
        enricher = MetadataEnricher({'tmdb': {'token': 'test-only'}}, directory, session)
        enricher._plex = Mock(return_value=[])
        return enricher, session

    def source(self, **values):
        return {'title': 'The Boys', 'source_name': 'Prime Video', 'media_type': 'tv',
                'artist': "Säsong 5, avsnitt 7 Fransmannen, kvinnan och mannen som kallas Mother's Milk",
                'position': 3714, 'duration': 4210, 'state': 'playing', **values}

    def test_prime_episode_text_supplies_series_identity_and_bypasses_old_empty_cache(self):
        for descriptor in ("Säsong 5, avsnitt 7 Episode title",
                           'Season 5, Episode 7 Episode title',
                           'Sa\u0308song 5, avsnitt 7 Episode title'):
            with self.subTest(descriptor=descriptor), tempfile.TemporaryDirectory() as directory:
                enricher, session = self.enricher(directory)
                enricher.cache['v2|tv||The Boys|'] = {}
                source = self.source(artist=descriptor)
                result = enricher.enrich(source)
                self.assertEqual(result['series_title'], 'The Boys')
                self.assertEqual(result['tmdb_image'], 'https://image.tmdb.org/t/p/original/poster.jpg')
                for key in ('title', 'artist', 'position', 'duration', 'state'):
                    self.assertEqual(result[key], source[key])
                self.assertNotIn('series_title', source)
                self.assertEqual(session.get.call_args_list[0].kwargs['params']['query'], 'The Boys')
                self.assertIn('v2|tv|The Boys|The Boys|', enricher.cache)

    def test_explicit_series_title_has_precedence(self):
        with tempfile.TemporaryDirectory() as directory:
            enricher, session = self.enricher(directory)
            result = enricher.enrich(self.source(series_title='Actual series', title='Episode title'))
            self.assertEqual(result['series_title'], 'Actual series')
            self.assertEqual(session.get.call_args_list[0].kwargs['params']['query'], 'Actual series')

    def test_unconfirmed_or_other_app_metadata_does_not_infer_a_series(self):
        for overrides in ({'artist': 'An ordinary artist'}, {'artist': 'Season 5'},
                          {'artist': 'Season 5, Episode'}, {'title': ''},
                          {'source_name': 'YouTube'}, {'media_type': 'movie'}):
            with self.subTest(overrides=overrides), tempfile.TemporaryDirectory() as directory:
                enricher, session = self.enricher(directory)
                # Movie lookup remains available; only check it is not reclassified as TV.
                if overrides.get('media_type') == 'movie':
                    result = enricher.enrich(self.source(**overrides))
                    self.assertEqual(result['media_type'], 'movie')
                    self.assertNotIn('series_title', result)
                else:
                    result = enricher.enrich(self.source(**overrides))
                    self.assertNotIn('series_title', result)
                    session.get.assert_not_called()

    def test_ambiguous_prime_series_has_no_tmdb_artwork(self):
        results = [{'id': 1, 'name': 'The Boys', 'first_air_date': '2019-07-26'},
                   {'id': 2, 'name': 'The Boys', 'first_air_date': '2010-01-01'}]
        with tempfile.TemporaryDirectory() as directory:
            enricher, session = self.enricher(directory, results)
            self.assertNotIn('tmdb_image', enricher.enrich(self.source()))
            self.assertEqual(session.get.call_count, 1)
            result = enricher.enrich(self.source(year='2019'))
            self.assertEqual(result['tmdb_id'], 1)

    def test_reported_year_requires_a_verifiable_matching_year(self):
        self.assertIsNone(unique_tmdb_match([{'id': 1, 'name': 'The Boys'}],
                                           'The Boys', '2019', 'tv'))

    def test_title_changes_do_not_reuse_the_previous_series_lookup(self):
        with tempfile.TemporaryDirectory() as directory:
            enricher, session = self.enricher(directory)
            enricher.enrich(self.source())
            changed = enricher.enrich(self.source(title='Another series'))
            self.assertEqual(changed['series_title'], 'Another series')
            searches = [call.kwargs['params']['query'] for call in session.get.call_args_list
                        if '/search/tv' in call.args[0]]
            self.assertEqual(searches, ['The Boys', 'Another series'])


if __name__ == '__main__':
    unittest.main()
