import pytest


@pytest.fixture
def sample_html() -> str:
    return """
    <html><head><title>Changelog</title><style>body{color:red}</style></head>
    <body>
      <h1>X Algorithm Changelog</h1>
      <p>home-mixer's <code>VideoOpenWeight</code> is 0.0 (cut to 0 on Nov 5).</p>
      <p>vm-ranker still has it at 0.07.</p>
    </body></html>
    """
