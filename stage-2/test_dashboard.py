"""Run with Playwright and Chromium installed, against a disposable instance."""
from playwright.sync_api import sync_playwright, expect
from test_api import ADV, RESET, PORT, call, reset
from test_stage2 import install, release


def check(page):
    origin = f'http://127.0.0.1:{PORT}'
    requests = []
    page.route('**/*',lambda route: (requests.append(route.request.url),route.continue_()))
    page.goto(origin+'/dashboard')
    test = page.get_by_test_id
    token, error = test('dashboard-token'),test('dashboard-error')
    rows, select = test('exposures'),test('exposures-ecosystem')
    expect(test('summary-day')).to_be_hidden()
    reset()
    token.fill('o')
    test('dashboard-refresh').click(timeout=2000)
    expect(error).to_be_visible()
    expect(rows).to_be_hidden()
    for bad in ['','unknown','a']:
        token.fill(bad)
        test('dashboard-open').click()
        expect(error).to_be_visible()
        expect(rows).to_be_hidden()
        token.fill('o')
        test('dashboard-refresh').click(timeout=2000)
        expect(error).to_be_visible()
        expect(rows).to_be_hidden()
    token.fill('o')
    token.press('Enter')
    expect(test('summary-risk')).to_have_text('0')
    expect(rows.locator(':scope > div')).to_have_count(0)
    call('/releases',release('1'),'f',expect=201)
    install()
    call('/advisories',dict(ADV,ecosystem='heron',advisory_id='Z.:_-00'),'f',expect=201)
    test('dashboard-refresh').click()
    expect(test('exposure-a/Z.:_-00-state')).to_have_text('open')
    install('b')
    with page.expect_response(origin+'/exposures?limit=50&ecosystem=heron'):
        select.select_option('heron')
    expect(rows.locator(':scope > div')).to_have_count(2)
    expect(test('exposure-b/Z.:_-00-state')).to_have_text('open')
    call('/deployments/b/scans',dict(day=0,packages=[]),'s')
    select.select_option('plain')
    expect(rows.locator(':scope > div')).to_have_count(0)
    select.select_option('')
    expect(rows.locator(':scope > div')).to_have_count(1)
    for i in range(1,53):
        call('/advisories',dict(ADV,ecosystem='heron',advisory_id=f'Z.:_-{i:02}'),'f',expect=201)
    day = 2**53+7
    call('/advisories/Z.:_-00/exploited',dict(day=day),'f')
    token.fill('changed')
    test('dashboard-refresh').click()
    for key,val in call('/summary').items():
        expect(test('summary-'+key.replace('_','-'))).to_have_text(str(val))
    expect(rows.locator(':scope > div')).to_have_count(50)
    for i in range(50):
        prefix = f'exposure-a/Z.:_-{i:02}'
        expect(rows.locator(':scope > div').nth(i)).to_have_attribute('data-testid',prefix)
        for name,value in [('state','overdue' if i else 'exploited'),('package','heron z'),
                           ('version','1'),('due','7')]:
            expect(test(prefix+'-'+name)).to_have_text(value)
    for eco in ['plain','wren','heron','crane','']:
        select.select_option(eco)
        expect(rows.locator(':scope > div')).to_have_count(50 if eco in ('heron','') else 0)
    select.select_option('heron')
    test('dashboard-refresh').click()
    expect(select).to_have_value('heron')
    for width in [360,1280]:
        page.set_viewport_size({'width':width,'height':800})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    test('dashboard-open').click()
    expect(error).to_be_visible()
    expect(rows).to_be_hidden()
    expect(test('summary-risk')).to_be_hidden()
    assert rows.locator(':scope > div').count() == 0
    assert test('summary-day').text_content() == ''
    reset()
    call('/releases',release('1!2.post1'),'f',expect=201)
    install(v='1!2.post1')
    call('/advisories',dict(ADV,ecosystem='heron',advisory_id='A.:-_',
                            ranges=[dict(introduced=None,fixed=None)],day=day),'f',expect=201)
    token.fill('o')
    token.press('Enter')
    expect(test('exposure-a/A.:-_-version')).to_have_text('1!2.post1')
    expect(test('exposure-a/A.:-_-due')).to_have_text(str(day+7))
    assert all(url.startswith(origin+'/') for url in requests)
    print('dashboard ok',len(requests),'same-origin requests')


if __name__ == '__main__':
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        check(browser.new_page())
        browser.close()
