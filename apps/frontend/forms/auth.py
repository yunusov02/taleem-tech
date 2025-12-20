from wtforms import Form, SelectField

from apps.branch.service import BranchService
from apps.dependencies import SessionDependency



class BranchSwitchForm(Form):
    branch = SelectField("Select Branch", choices=[])


    @classmethod
    async def create(
        cls,
        centre_id: str,
        session: SessionDependency,
        branch_id: str | None = None,
        obj = None,
        formdata = None,
    ):

        branches = await BranchService.get_all_branchs_by_centre(centre_id, session, None)
        
        form = cls(obj=obj, formdata=formdata)

        form.branch.choices = [(str(branch.id), branch.name) for branch in branches]

        if formdata is None and branch_id:
            form.branch.data = branch_id

        return form
    


