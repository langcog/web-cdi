from .administration_views import (AddNewParentTest,  # noqa
                                   EditAdministrationViewTest)
from .ajax_views import AjaxChargeStatusTest, AjaxDemographicFormsTest  # noqa
from .console import ConsoleViewTest  # noqa
from .console_counts import ActiveAdministrationCountsTest  # noqa
from .deleted_rows import (AdminCannotRemoveDataTest,  # noqa
                           DeletedRowCapTest, DeletedRowCatDownloadTest,
                           DeletedRowDownloadTest,
                           DeletedRowParticipantLinkTest,
                           DeletedRowPrefillTest, DeletedRowRepeatNumTest,
                           DeletingKeepsDataTest)
from .download_data_views import PDFAdministrationDetailViewTest  # noqa
from .instrument_views import AddInstrumentsTest  # noqa
from .no_user_redirect import NoUserRedirectTest  # noqa
from .paired_studies import PairedStudyCreateViewTest  # noqa
from .profile import ProileTestCase  # noqa
from .qa_round2 import (ExternalSourceTextTest, GroupNameTest,  # noqa
                        GroupNumberFieldsTest, GroupTableOrderTest,
                        LowerOldDefaultMinimumTimeTest)
from .study_edit_data_views import ImportDataTest  # noqa
from .study_settings_views import AddPairedStudyTest  # noqa
from .study_settings_views import AddStudyViewTest, UpdateStudyTest
from .views_tests import OverflowTest  # noqa
from .views_tests import EmptySelectionDownloadTest  # noqa
from .views_tests import NoCompletedDownloadTest  # noqa
from .views_tests import RepeatedItemLabelDownloadTest  # noqa
from .views_tests import DownloadCleanupTest  # noqa
from .views_tests import CompletedNotReadyDownloadTest  # noqa
from .views_tests import (AdminNewTest, ConsoleTest,  # ßnoqa
                          StudyCreateViewTest)
from .cross_researcher import CrossResearcherAccessTest  # noqa
from .new_parent_links import (BypassLinkTest,  # noqa
                               NoDemographicParametersTest, SourceIdLinkTest,
                               SourceIdResumeTest)
from .group_subject_ids import GroupSubjectIdTest  # noqa
from .console_markup import (ConsoleMarkupTest, ConsoleSearchTest,  # noqa
                             LicenceRequiredLabelTest, NavbarActiveTest)
from .summary_download import StudySpecificBackgroundColumnsTest, SummaryDownloadTextTest  # noqa
