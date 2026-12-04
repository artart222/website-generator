# نوشتن پلاگین‌های سفارشی

[English](writing-plugins.md)

این آموزش نشان می‌دهد چطور برای Website Generator پلاگین سفارشی بسازید.

## مبانی پلاگین

پلاگین‌ها کلاس‌های پایتونی هستند که از `BasePlugin` ارث می‌برند و در پوشهٔ `plugins/` قرار می‌گیرند. آن‌ها می‌توانند به چرخهٔ ساخت قلاب شوند تا رفتار را تغییر دهند. از نسخهٔ 0.10 `BasePlugin` زیرکلاس تنها کلاس افزونه، `wg_contracts.Extension`، است: همهٔ این‌ها روی یک زیرکلاس `Extension` هم کار می‌کند که می‌تواند مدل، منبع محتوا و موتور قالب هم ثبت کند (راهنمای نویسندگان افزونه را ببینید).

## گام ۱: ساختن فایل پلاگین

فایل `plugins/my_plugin.py` را بسازید:

```python
from plugins.base_plugin import BasePlugin

class MyPlugin(BasePlugin):
    """My custom plugin example."""

    def __init__(self):
        super().__init__()

    # Hook methods
    def after_config_loaded(self, site, config, fs_manager, extension_manager):
        """Called after configuration is loaded."""
        print("Config loaded!")

    def before_build(self, site, config, fs_manager):
        """Called before build starts."""
        print("Starting build...")

    def after_pages_discovered(self, site, config, fs_manager):
        """Called after pages are discovered."""
        print(f"Found {len(site.pages)} pages")

    def after_build(self, site, config, fs_manager):
        """Called after build completes."""
        print("Build complete!")
```

## گام ۲: فعال کردن پلاگین

نام کلاس را به `extensions.enabled` در `config.yaml` بیفزایید. پلاگین‌ها و
افزونه‌ها همین یک فهرست را به ترتیب بارگذاری به اشتراک می‌گذارند:

```yaml
extensions:
  enabled:
    - wg-sitemap        # an extension package
    - MyPlugin          # a plugin class in the plugins/ package
    - my_pkg.hooks:MyOtherPlugin   # any importable BasePlugin subclass
```

فهرست قدیمی `plugins:` در سطح بالا هنوز کار می‌کند ولی هشدار منسوخ بودن
در لاگ می‌نویسد. hookها فقط آرگومان‌هایی را می‌گیرند که نام برده‌اند (یا با
`**kwargs` همه را)، پس hookی که برای آرگومان‌های کمتر نوشته شده، وقتی ساخت
آرگومان‌های بیشتری می‌دهد هم کار می‌کند. hookی که شکست بخورد ساخت سخت‌گیر
را با `PluginError` متوقف می‌کند؛ با `build.strict: false` در لاگ ثبت می‌شود و ساخت ادامه می‌یابد.

یک بستهٔ افزونه هم می‌تواند پلاگین داشته باشد: متد
`register_plugins(self, registry)` را پیاده کنید و
`registry.register("MyPlugin", MyPlugin)` را صدا بزنید.

## گام ۳: آزمودن پلاگین

```bash
wg build
```

باید پیام‌های print را در لاگ‌ها ببینید.

## نمونه‌های رایج hook

### افزودن دادهٔ سفارشی

```python
def after_collections_loaded(self, site, config, fs_manager):
    """Add custom data to site."""
    site.data['custom_var'] = 'Hello from plugin'
```

دسترسی در قالب‌ها: `{{ site.data.custom_var }}`

### تغییر صفحه‌ها

```python
def after_pages_discovered(self, site, config, fs_manager):
    """Modify page metadata."""
    for page in site.pages:
        if 'custom' in page.tags:
            page.metadata['special'] = True
```

### ساختن فایل‌های اضافی

```python
def after_build(self, site, config, fs_manager):
    """Generate additional output files."""
    output_dir = Path(config.get('build.output_directory'))
    extra_file = output_dir / 'extra.json'

    data = {'generated': True, 'pages': len(site.pages)}
    fs_manager.write_file(extra_file, json.dumps(data))
```

### پردازش سفارشی محتوا

```python
def after_pages_modeled(self, project, site, config):
    """Custom processing after modeling."""
    for page in site.pages:
        # Custom logic here
        pass
```

## پلاگین با پیکربندی

```python
class ConfigurablePlugin(BasePlugin):
    """Plugin that reads config."""

    def after_config_loaded(self, site, config, fs_manager, extension_manager):
        self.my_setting = config.get('plugins.my_plugin.setting', 'default')

    def before_build(self, site, config, fs_manager):
        print(f"My setting: {self.my_setting}")
```

پیکربندی:
```yaml
extensions:
  enabled:
    - ConfigurablePlugin

plugins.my_plugin.setting: custom_value
```

## مدیریت خطا

```python
def after_pages_discovered(self, site, config, fs_manager):
    try:
        # Risky operation
        pass
    except Exception as e:
        self.logger.error(f"Plugin error: {e}")
```

## بهترین روش‌ها

1. نام‌های گویا برای کلاس‌ها بگذارید
2. متدهای hook را مستند کنید
3. خطاها را بی‌دردسر مدیریت کنید
4. به‌جای print از logging استفاده کنید
5. هر پلاگین را روی یک موضوع متمرکز نگه دارید
6. پلاگین‌ها را جداگانه بیازمایید
7. پیکربندی را اختیاری کنید
8. از قراردادهای نام‌گذاری پیروی کنید

## چرخهٔ عمر پلاگین

hookها به این ترتیب صدا زده می‌شوند:
1. `after_config_loaded`
2. `before_build`
3. `after_pages_discovered`
4. `after_collections_loaded`
5. `after_routes_built`
6. `after_build`

## پلاگین‌های پیشرفته

### استفاده از کتابخانه‌های بیرونی

```python
import requests

class APICallPlugin(BasePlugin):
    def after_build(self, site, config, fs_manager):
        response = requests.get('https://api.example.com/data')
        site.data['api_data'] = response.json()
```

### پاییدن فایل‌ها

```python
import time

class WatchPlugin(BasePlugin):
    def after_build(self, site, config, fs_manager):
        # Monitor files and trigger rebuilds
        pass
```

### پلاگین‌های یکپارچگی

```python
class AnalyticsPlugin(BasePlugin):
    def after_routes_built(self, site, config, fs_manager):
        # Add analytics tracking to pages
        for page in site.pages:
            page.metadata['analytics_id'] = 'GA-XXXXX'
```

## آزمودن پلاگین‌ها

فایل `tests/test_my_plugin.py` را بسازید:

```python
import pytest
from plugins.my_plugin import MyPlugin

def test_plugin_initialization():
    plugin = MyPlugin()
    assert plugin is not None

def test_hook_execution():
    plugin = MyPlugin()
    # Mock site, config, etc.
    plugin.after_config_loaded(site, config, fs_manager, extension_manager)
```

## توزیع

برای به اشتراک گذاشتن پلاگین‌ها:
1. آن را به‌صورت ماژول پایتون بسته‌بندی کنید
2. روش نصب را مستند کنید
3. نمونه‌های پیکربندی فراهم کنید
4. آزمون‌ها را همراهش بگذارید
5. آن را به فهرست پلاگین‌ها بیفزایید (قابلیت آینده)
