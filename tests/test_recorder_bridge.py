import sys
import http.client
import json
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import recorder_bridge as recorder


class StructureItemsTests(unittest.TestCase):
    def setUp(self):
        recorder.salt = b"unit-test-key"
        self.xml = ET.fromstring("""<workbook>
          <worksheets><worksheet name="Sales"><table>
            <rows total="true"/><cols/>
            <view><shelf-sort-v2 dimension-to-sort="[db].[none:Region:nk]"
              direction="DESC" shelf="rows" measure-to-sort-by="[db].[sum:Sales:qk]"/>
              <subtotals><column>[db].[none:Region:nk]</column></subtotals>
              <filter column="[db].[none:Region:nk]"/>
            </view>
            <style><style-rule element="mark">
              <format attr="mark-labels-show" value="true"/>
              <format attr="mark-transparency" value="0.5"/>
              <format attr="mark-color" value="#336699"/>
            </style-rule></style>
            <panes><pane id="0">
              <customized-label><formatted-text><run>Private label text</run></formatted-text></customized-label>
              <customized-tooltip><formatted-text><run>Private tooltip text</run></formatted-text></customized-tooltip>
              <reference-line id="line0" axis-column="[db].[sum:Sales:qk]"
                value-column="[db].[sum:Profit:qk]" formula="average" scope="per-cell"/>
              <reference-line id="band0" axis-column="[db].[sum:Sales:qk]"
                paired-id="band1"/>
              <reference-line id="box0" axis-column="[db].[sum:Sales:qk]"
                boxplot-whisker-type="minmax"/>
              <trendline/><forecast-specification/><annotation/><mark-sizing/>
            </pane></panes>
          </table></worksheet></worksheets>
          <dashboards><dashboard name="Dashboard"><zones>
            <zone name="Sales" x="10" y="20" w="300" h="200"/>
          </zones></dashboard></dashboards>
          <actions><action name="Filter action"/></actions>
          <datasources><datasource name="Parameters">
            <column name="[Parameters].[Bin]" value="42" param-domain-type="any"/>
          </datasource><datasource name="Orders"><column name="[Orders].[Calc]"
            caption="Calculated"><calculation formula="1 + 1"/></column></datasource></datasources>
        </workbook>""")

    def items(self):
        inventory = {
            "worksheets": [{"id": "sheet-id", "name": "Sales", "index": 0, "hidden": False}],
            "dashboards": [{"id": "dashboard-id", "name": "Dashboard", "index": 1, "hidden": False}],
        }
        return recorder.structure_items(self.xml, inventory, "Sales")

    def test_expected_authoring_categories_are_collected(self):
        kinds = {item["kind"] for item in self.items()}
        expected = {
            "シート", "ダッシュボード要素", "アクション", "計算フィールド",
            "パラメーター値", "総計", "小計", "ラベル表示", "ラベル文面",
            "ツールヒント文面", "並べ替え", "リファレンスライン",
            "リファレンスバンド・分布", "箱ひげ図", "トレンドライン",
            "予測", "注釈", "マークサイズ", "フィルター条件",
            "マークの色", "マークの透明度",
        }
        self.assertTrue(expected.issubset(kinds))

    def test_color_encoding_palette_change_has_stable_identity(self):
        inventory = {"worksheets": [{"id": "sheet-id", "name": "Sales"}]}
        before = ET.fromstring("""<workbook><worksheets><worksheet name="Sales"><table>
          <encodings><color column="[db].[sum:Sales:qk]"/></encodings>
          <style><style-rule element="mark"><encoding attr="color"
            field="[db].[sum:Sales:qk]" type="interpolated"
            palette="blue_10_0" num-steps="5"/></style-rule></style>
        </table></worksheet></worksheets></workbook>""")
        after = ET.fromstring("""<workbook><worksheets><worksheet name="Sales"><table>
          <encodings><color column="[db].[sum:Sales:qk]"/></encodings>
          <style><style-rule element="mark"><encoding attr="color"
            field="[db].[sum:Sales:qk]" type="interpolated"
            palette="orange_10_0" num-steps="5"/></style-rule></style>
        </table></worksheet></worksheets></workbook>""")
        old = next(item for item in recorder.structure_items(before, inventory, "Sales")
                   if item["kind"] == "マークの色")
        new = next(item for item in recorder.structure_items(after, inventory, "Sales")
                   if item["kind"] == "マークの色")
        self.assertEqual(old["key"], new["key"])
        self.assertNotEqual(old["state"], new["state"])
        self.assertIn("blue_10_0", old["detail"])
        self.assertIn("orange_10_0", new["detail"])

    def test_plain_color_field_encoding_does_not_duplicate_field_assignment(self):
        root = ET.fromstring("""<workbook><worksheets><worksheet name="Sales"><table>
          <encodings><color column="[db].[sum:Sales:qk]"/></encodings>
          <style><style-rule element="mark"><encoding attr="color"
            field="[db].[sum:Sales:qk]" type="quantitative"/>
          </style-rule></style>
        </table></worksheet></worksheets></workbook>""")
        inventory = {"worksheets": [{"id": "sheet-id", "name": "Sales"}]}
        items = recorder.structure_items(root, inventory, "Sales")
        self.assertNotIn("マークの色", {item["kind"] for item in items})

    def test_color_field_change_does_not_look_like_palette_change(self):
        inventory = {"worksheets": [{"id": "sheet-id", "name": "Sales"}]}
        before = ET.fromstring("""<workbook><worksheets><worksheet name="Sales"><table>
          <style><style-rule element="mark"><encoding attr="color"
            field="[db].[sum:Sales:qk]" type="interpolated"
            palette="blue_10_0"/></style-rule></style>
        </table></worksheet></worksheets></workbook>""")
        after = ET.fromstring("""<workbook><worksheets><worksheet name="Sales"><table>
          <style><style-rule element="mark"><encoding attr="color"
            field="[db].[sum:Profit:qk]" type="interpolated"
            palette="blue_10_0"/></style-rule></style>
        </table></worksheet></worksheets></workbook>""")
        old = next(item for item in recorder.structure_items(before, inventory, "Sales")
                   if item["kind"] == "マークの色")
        new = next(item for item in recorder.structure_items(after, inventory, "Sales")
                   if item["kind"] == "マークの色")
        self.assertNotEqual(old["key"], new["key"])
        self.assertEqual(old["state"], new["state"])

    def test_adding_color_encoding_keeps_existing_field_identity(self):
        inventory = {"worksheets": [{"id": "sheet-id", "name": "Sales"}]}
        before = ET.fromstring("""<workbook><worksheets><worksheet name="Sales"><table>
          <style><style-rule element="mark">
            <encoding attr="color" field="[db].[sum:Sales:qk]"
              type="interpolated" palette="orange_10_0"/>
          </style-rule></style>
        </table></worksheet></worksheets></workbook>""")
        after = ET.fromstring("""<workbook><worksheets><worksheet name="Sales"><table>
          <style><style-rule element="mark">
            <encoding attr="color" field="[db].[usr:Profit Ratio:qk]"
              type="interpolated" palette="blue_10_0"/>
            <encoding attr="color" field="[db].[sum:Sales:qk]"
              type="interpolated" palette="orange_10_0"/>
          </style-rule></style>
        </table></worksheet></worksheets></workbook>""")
        old_items = recorder.structure_items(before, inventory, "Sales")
        new_items = recorder.structure_items(after, inventory, "Sales")
        old_sales = next(item for item in old_items
                         if item["kind"] == "マークの色" and item["field"] == "合計(Sales)")
        new_sales = next(item for item in new_items
                         if item["kind"] == "マークの色" and item["field"] == "合計(Sales)")
        new_profit = next(item for item in new_items
                          if item["kind"] == "マークの色" and item["field"] == "Profit Ratio")
        self.assertEqual(old_sales["key"], new_sales["key"])
        self.assertNotEqual(old_sales["key"], new_profit["key"])

    def test_non_color_encoding_options_are_collected(self):
        root = ET.fromstring("""<workbook><worksheets><worksheet name="Sales"><table>
          <style><style-rule element="mark">
            <encoding attr="size" field="[db].[sum:Sales:qk]"
              type="quantitative" range-min="2" range-max="20"/>
            <encoding attr="shape" field="[db].[none:Category:nk]"
              shape-palette="tableau10"/>
          </style-rule></style>
        </table></worksheet></worksheets></workbook>""")
        inventory = {"worksheets": [{"id": "sheet-id", "name": "Sales"}]}
        items = recorder.structure_items(root, inventory, "Sales")
        by_kind = {item["kind"]: item for item in items}
        self.assertIn("マークサイズ", by_kind)
        self.assertIn("マーク形状", by_kind)
        self.assertIn("range-min=2", by_kind["マークサイズ"]["detail"])
        self.assertIn("shape-palette=tableau10", by_kind["マーク形状"]["detail"])

    def test_requested_content_is_available_in_history_details(self):
        items = self.items()
        serialized = repr(items)
        self.assertIn("Private label text", serialized)
        self.assertIn("Private tooltip text", serialized)
        self.assertIn("1 + 1", serialized)
        parameter = next(item for item in self.items() if item["kind"] == "パラメーター値")
        self.assertIn("42", parameter["detail"])
        self.assertNotEqual(parameter["state"], "42")

    def test_total_toggle_has_stable_identity_and_distinct_state(self):
        before = ET.fromstring("<workbook><worksheets><worksheet name='Sales'><table><rows total='false'/><cols/></table></worksheet></worksheets></workbook>")
        after = ET.fromstring("<workbook><worksheets><worksheet name='Sales'><table><rows total='true'/><cols/></table></worksheet></worksheets></workbook>")
        inventory = {"worksheets": [{"id": "sheet-id", "name": "Sales"}]}
        a = recorder.structure_items(before, inventory, "Sales")
        b = recorder.structure_items(after, inventory, "Sales")
        row_a = next(item for item in a if item["kind"] == "総計")
        row_b = next(item for item in b if item["kind"] == "総計")
        self.assertEqual(row_a["key"], row_b["key"])
        self.assertNotEqual(row_a["state"], row_b["state"])


class TableauRootTests(unittest.TestCase):
    def test_windows_uses_local_app_data(self):
        local = Path("profile") / "AppData" / "Local"
        self.assertEqual(
            recorder.tableau_root("nt", local_app_data=local, home=Path("profile")),
            local / "Tableau",
        )

    def test_windows_falls_back_to_default_local_app_data(self):
        home = Path("profile")
        self.assertEqual(
            recorder.tableau_root("nt", local_app_data="", home=home),
            home / "AppData" / "Local" / "Tableau",
        )

    def test_macos_uses_application_support(self):
        home = Path("profile")
        self.assertEqual(
            recorder.tableau_root("posix", home=home),
            home / "Library" / "Application Support" / "Tableau",
        )

    def test_current_process_is_detected(self):
        self.assertTrue(recorder.process_running(recorder.os.getpid()))


class ExportEndpointTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.previous_port = recorder.PORT
        self.server = recorder.HTTPServer(("127.0.0.1", 0), recorder.Handler)
        recorder.PORT = self.server.server_port
        self.server.key = b"export-test-key"
        self.server.download_directory = Path(self.folder.name)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        recorder.PORT = self.previous_port
        self.folder.cleanup()

    def request(self, payload, key="export-test-key"):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        connection.request("POST", "/export", body=body, headers={
            "Content-Type": "application/json",
            "X-Recorder-Key": key,
        })
        response = connection.getresponse()
        result = json.loads(response.read())
        connection.close()
        return response.status, result

    def test_csv_export_is_saved_with_a_safe_name(self):
        status, result = self.request({"format": "csv", "content": "\ufeffa,b\r\n1,2"})
        path = Path(self.folder.name) / result["filename"]
        self.assertEqual(status, 201)
        self.assertRegex(result["filename"], r"^Tableau-[0-9TZ.]+\.csv$")
        self.assertEqual(path.read_bytes(), "\ufeffa,b\r\n1,2".encode("utf-8"))
        if recorder.os.name != "nt":
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_json_export_is_saved_as_utf8(self):
        content = '[{"action":"配置","field":"Sales"}]'
        status, result = self.request({"format": "json", "content": content})
        self.assertEqual(status, 201)
        self.assertEqual(
            (Path(self.folder.name) / result["filename"]).read_text(encoding="utf-8"),
            content,
        )

    def test_export_requires_the_pairing_key(self):
        status, _ = self.request({"format": "csv", "content": "a,b"}, key="wrong")
        self.assertEqual(status, 403)
        self.assertEqual(list(Path(self.folder.name).iterdir()), [])

    def test_preflight_allows_the_export_request(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        connection.request("OPTIONS", "/export")
        response = connection.getresponse()
        response.read()
        self.assertEqual(response.status, 200)
        self.assertIn("POST", response.getheader("Access-Control-Allow-Methods"))
        connection.close()


class StopwatchEndpointTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.previous_port = recorder.PORT
        self.server = recorder.HTTPServer(("127.0.0.1", 0), recorder.Handler)
        recorder.PORT = self.server.server_port
        self.server.key = b"stopwatch-test-key"
        self.server.stopwatch_path = Path(self.folder.name) / "stopwatch.json"
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        recorder.PORT = self.previous_port
        self.folder.cleanup()

    def request(self, method, payload=None, key="stopwatch-test-key"):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"X-Recorder-Key": key}
        if body is not None:
            headers["Content-Type"] = "application/json"
        connection.request(method, "/stopwatch", body=body, headers=headers)
        response = connection.getresponse()
        result = json.loads(response.read())
        connection.close()
        return response.status, result

    def test_state_round_trips_and_is_private(self):
        state = {"elapsedMs": 12000, "startedAtMs": None, "visible": True}
        status, result = self.request("GET")
        self.assertEqual((status, result), (200, {"state": None}))
        status, result = self.request("POST", state)
        self.assertEqual(status, 200)
        self.assertEqual(result["state"], state)
        status, result = self.request("GET")
        self.assertEqual(result["state"], state)
        if recorder.os.name != "nt":
            self.assertEqual(self.server.stopwatch_path.stat().st_mode & 0o777, 0o600)

    def test_invalid_or_unauthorized_state_is_rejected(self):
        state = {"elapsedMs": 1, "startedAtMs": None, "visible": False}
        status, _ = self.request("POST", state, key="wrong")
        self.assertEqual(status, 403)
        status, _ = self.request(
            "POST", {"elapsedMs": -1, "startedAtMs": None, "visible": False}
        )
        self.assertEqual(status, 400)
        self.assertFalse(self.server.stopwatch_path.exists())

    @unittest.skipIf(recorder.os.name == "nt", "Windows symlink setup needs elevation")
    def test_state_write_replaces_symlink_without_following_it(self):
        target = Path(self.folder.name) / "unrelated.json"
        target.write_text("leave unchanged", encoding="utf-8")
        self.server.stopwatch_path.symlink_to(target)
        state = {"elapsedMs": 9000, "startedAtMs": None, "visible": True}
        recorder.write_stopwatch_state(self.server.stopwatch_path, state)
        self.assertEqual(target.read_text(encoding="utf-8"), "leave unchanged")
        self.assertFalse(self.server.stopwatch_path.is_symlink())
        self.assertEqual(
            json.loads(self.server.stopwatch_path.read_text(encoding="utf-8")), state
        )

    def test_preflight_allows_stopwatch_storage(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        connection.request("OPTIONS", "/stopwatch")
        response = connection.getresponse()
        response.read()
        self.assertEqual(response.status, 200)
        self.assertIn("POST", response.getheader("Access-Control-Allow-Methods"))
        connection.close()


if __name__ == "__main__":
    unittest.main()
